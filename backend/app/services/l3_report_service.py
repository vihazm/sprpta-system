"""Reports and export for Level 3 (UC-L3-04, F-32). Each report is one SQL query: the preview shows its first rows and
the CSV export all of them, so the two always agree.

Level 3 sees everything, but the reports hold no complainant name or contact: they list cases, decisions and
recommendations. Exporting is written to the audit trail.
"""

import csv
import io
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core.timezone import LOCAL
from app.models import (
    Area,
    CaseDecision,
    Complaint,
    ComplaintCategory,
    Person,
    Recommendation,
    Severity,
    User,
)
from app.schemas.l3_reports import ReportFilters, ReportOut, ReportType
from app.services import audit_service
from app.services.auth_service import Principal
from app.services.l2_case_service import OUTCOME_LABEL, overdue
from app.services.portal_suggestion_service import in_register

PREVIEW_ROWS = 50


@dataclass
class Report:
    title: str
    columns: list[str]
    query: Select
    cells: Callable[..., list[str]]  # one result row to the text of its cells


def _words(value) -> str:
    """An enum value as text: "under_consideration" becomes "Under consideration"."""
    return str(value.value if hasattr(value, "value") else value).replace("_", " ").capitalize() if value else ""


def _day(moment: datetime | date | None) -> str:
    if moment is None:
        return ""
    return (moment.astimezone(LOCAL).date() if isinstance(moment, datetime) else moment).isoformat()


def _period(column, f: ReportFilters) -> list:
    conditions = []
    if f.date_from:
        conditions.append(column >= datetime.combine(f.date_from, time(), LOCAL))
    if f.date_to:
        conditions.append(column < datetime.combine(f.date_to + timedelta(days=1), time(), LOCAL))
    return conditions


def _case_conditions(f: ReportFilters) -> list:
    conditions = []
    for column, value in ((Complaint.area_id, f.area_id), (Complaint.category_id, f.category_id), (Complaint.severity_id, f.severity_id)):
        if value:
            conditions.append(column == value)
    return conditions


def _cases(f: ReportFilters) -> Report:
    late = or_(overdue(), overdue(level3=True))
    query = (
        select(Complaint, Area.name, ComplaintCategory.name, Severity.name, late)
        .join(Severity, Severity.id == Complaint.severity_id)
        .outerjoin(Area, Area.id == Complaint.area_id)
        .outerjoin(ComplaintCategory, ComplaintCategory.id == Complaint.category_id)
        .where(Complaint.registered_at.is_not(None), *_period(Complaint.registered_at, f), *_case_conditions(f))
        .order_by(Complaint.registered_at.desc(), Complaint.id.desc())
    )
    if f.status:
        query = query.where(Complaint.status == f.status)
    return Report(
        title="Complaint register",
        columns=["Reference", "Registered", "Area", "Category", "Severity", "Status", "Subject", "Overdue"],
        query=query,
        cells=lambda c, area, category, severity, late: [
            c.reference_number, _day(c.registered_at), area or "", category or "", severity, _words(c.status),
            c.subject or "", "Yes" if late else "No",
        ],
    )


def _decisions(f: ReportFilters) -> Report:
    query = (
        select(CaseDecision, Complaint.reference_number, Area.name, ComplaintCategory.name, Severity.name, User.full_name)
        .join(Complaint, Complaint.id == CaseDecision.complaint_id)
        .join(Severity, Severity.id == Complaint.severity_id)
        .join(User, User.id == CaseDecision.decided_by_user_id)
        .outerjoin(Area, Area.id == Complaint.area_id)
        .outerjoin(ComplaintCategory, ComplaintCategory.id == Complaint.category_id)
        .where(*_period(CaseDecision.decided_at, f), *_case_conditions(f))
        .order_by(CaseDecision.decided_at.desc(), CaseDecision.id.desc())
    )
    return Report(
        title="Decisions and outcomes",
        columns=["Reference", "Decided", "Area", "Category", "Severity", "Action", "Outcome", "Decided by"],
        query=query,
        cells=lambda d, reference, area, category, severity, officer: [
            reference, _day(d.decided_at), area or "", category or "", severity, _words(d.action), OUTCOME_LABEL[d.outcome].capitalize(), officer,
        ],
    )


def _recommendations(f: ReportFilters) -> Report:
    query = (
        select(Recommendation, Person.full_name)
        .outerjoin(Person, Person.id == Recommendation.subject_person_id)
        .where(in_register(), *_period(Recommendation.created_at, f))
        .order_by(Recommendation.created_at.desc(), Recommendation.id.desc())
    )
    if f.recommendation_type:
        query = query.where(Recommendation.recommendation_type == f.recommendation_type)
    if f.recommendation_status:
        query = query.where(Recommendation.status == f.recommendation_status)
    return Report(
        title="Recommendations",
        columns=["Received", "Type", "Title", "Status", "Person commended", "Status changed"],
        query=query,
        cells=lambda r, person: [
            _day(r.received_date or r.created_at), _words(r.recommendation_type), r.title, _words(r.status),
            person or "", _day(r.status_changed_at),
        ],
    )


REPORTS: dict[ReportType, Callable[[ReportFilters], Report]] = {
    "cases": _cases,
    "decisions": _decisions,
    "recommendations": _recommendations,
}


def _cells(report: Report, row) -> list[str]:
    """A row as text. Some registered complaints have no reference number, so an empty value is a blank cell."""
    return ["" if cell is None else str(cell) for cell in report.cells(*row)]


def _safe(cell: str) -> str:
    """A spreadsheet runs a cell that starts with these characters as a formula, so the export marks it as text."""
    return "'" + cell if cell[:1] in ("=", "+", "-", "@") else cell


def preview(db: Session, report_type: ReportType, f: ReportFilters) -> ReportOut:
    report = REPORTS[report_type](f)
    total = db.scalar(select(func.count()).select_from(report.query.order_by(None).subquery())) or 0
    rows = db.execute(report.query.limit(PREVIEW_ROWS)).all()
    return ReportOut(
        type=report_type, title=report.title, columns=report.columns, rows=[_cells(report, row) for row in rows], total=total
    )


def export_csv(db: Session, principal: Principal, report_type: ReportType, f: ReportFilters) -> str:
    report = REPORTS[report_type](f)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(report.columns)
    for row in db.execute(report.query):
        writer.writerow(_safe(cell) for cell in _cells(report, row))
    audit_service.record(
        db, principal, action="report.export", entity_type="report", entity_id=None,
        details={"report": report_type, "filters": f.model_dump(mode="json", exclude_none=True)},
    )
    db.commit()
    return out.getvalue()
