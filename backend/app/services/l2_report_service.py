"""The Level 2 area report: the figures of one area for a chosen period, to read on screen or download (PDF, CSV).

Always the officer's own area (`_in_area`). The dates are plain days in local time, both included. Each figure comes
with the same number of days straight before the period so the officer can see the change. Received is counted by
the day the case was forwarded to the area, like the dashboard; decided, closed and escalated by the day it happened.
The decide-time and on-time figures use the statistics service's calendar-day maths, which also drops the time a
case spent Incomplete. A download is written to the audit trail. The files hold counts and days only.
"""

import csv
import io
from datetime import date, datetime, time, timedelta
from typing import Any

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.core.enums import DecisionOutcome
from app.core.timezone import LOCAL
from app.models import Area, CaseDecision, Complaint, ComplaintCategory, Severity
from app.schemas.l2_reports import AreaReportOut, BreakdownRow, Count, Measure
from app.services import audit_service, report_pdf
from app.services import l2_case_service as cases
from app.services.auth_service import Principal
from app.services.complaint_intake_service import ComplaintError
from app.services.l3_report_service import _safe as safe_cell  # a spreadsheet must not run a cell as a formula
from app.services.statistics_service import NOT_SET, _stage

MAX_DAYS = 366  # about a year


def validate_period(date_from: date, date_to: date) -> None:
    if date_from > date_to:
        raise ComplaintError(422, "bad_period", "The start date must be on or before the end date.")
    if date_to > datetime.now(LOCAL).date():
        raise ComplaintError(422, "bad_period", "The report cannot include days that have not happened yet.")
    if (date_to - date_from).days + 1 > MAX_DAYS:
        raise ComplaintError(422, "bad_period", f"Choose a period of at most {MAX_DAYS} days.")


def previous_period(date_from: date, date_to: date) -> tuple[date, date]:
    """The same number of days straight before the period."""
    days = (date_to - date_from).days + 1
    end = date_from - timedelta(days=1)
    return end - timedelta(days=days - 1), end


def _bounds(date_from: date, date_to: date) -> tuple[datetime, datetime]:
    return datetime.combine(date_from, time(), LOCAL), datetime.combine(date_to + timedelta(days=1), time(), LOCAL)


def _words(value: str) -> str:
    return value.replace("_", " ").capitalize()


def _outcome(value: str) -> str:
    return cases.OUTCOME_LABEL[DecisionOutcome(value)].capitalize()


class _Period:
    """What happened in one period: the headline counts and the four breakdowns, as plain numbers."""

    def __init__(self, db: Session, officer: Principal, date_from: date, date_to: date) -> None:
        start, end = _bounds(date_from, date_to)
        area = cases._in_area(officer)

        def within(column) -> list:
            return [*area, column >= start, column < end]

        self.received = cases._count(db, *within(Complaint.forwarded_at))
        self.closed = cases._count(db, *within(Complaint.closed_at))
        self.escalated = cases._count(db, *within(Complaint.escalated_at))

        decided, on_time, average = db.execute(
            select(*_stage(Complaint.decided_at, Severity.decide_days))
            .select_from(Complaint)
            .join(Severity, Severity.id == Complaint.severity_id)
            .where(*within(Complaint.decided_at))
        ).one()
        self.decided = decided
        self.on_time_percent = round(100 * on_time / decided, 1) if decided else None
        self.average_decide_days = round(float(average), 1) if average is not None else None

        received = within(Complaint.forwarded_at)
        self.categories = dict(
            db.execute(
                select(func.coalesce(ComplaintCategory.name, NOT_SET), func.count())
                .select_from(Complaint)
                .outerjoin(ComplaintCategory, ComplaintCategory.id == Complaint.category_id)
                .where(*received)
                .group_by(ComplaintCategory.name)
            ).all()
        )
        self.severities = dict(  # every severity, in rank order
            db.execute(
                select(Severity.name, func.count(Complaint.id))
                .select_from(Severity)
                .outerjoin(Complaint, and_(Complaint.severity_id == Severity.id, *received))
                .group_by(Severity.id)
                .order_by(Severity.rank)
            ).all()
        )
        self.outcomes = self._decisions(db, CaseDecision.outcome, within(Complaint.decided_at))
        self.actions = self._decisions(db, CaseDecision.action, within(Complaint.decided_at))

    @staticmethod
    def _decisions(db: Session, column, conditions: list) -> dict[str, int]:
        """The decisions of the cases decided in the period, counted per outcome or per action."""
        rows = (
            db.execute(
                select(column, func.count())
                .select_from(CaseDecision)
                .join(Complaint, Complaint.id == CaseDecision.complaint_id)
                .where(*conditions)
                .group_by(column)
            )
            .all()
        )
        return {key.value: n for key, n in rows}


def _rows(now: dict[str, int], before: dict[str, int], *, label=lambda key: key, keep_order: bool = False) -> list[BreakdownRow]:
    keys = [*now, *(k for k in before if k not in now)]
    if not keep_order:
        keys.sort(key=lambda k: (-now.get(k, 0), -before.get(k, 0), k))
    return [
        BreakdownRow(key=k, label=label(k), current=now.get(k, 0), previous=before.get(k, 0))
        for k in keys
        if now.get(k, 0) or before.get(k, 0) or keep_order
    ]


def report(db: Session, officer: Principal, date_from: date, date_to: date) -> AreaReportOut:
    validate_period(date_from, date_to)
    area_id = cases._area_id(officer)
    previous_from, previous_to = previous_period(date_from, date_to)
    now = _Period(db, officer, date_from, date_to)
    before = _Period(db, officer, previous_from, previous_to)
    area = db.get(Area, area_id)
    return AreaReportOut(
        area=area.name if area else "",
        date_from=date_from,
        date_to=date_to,
        previous_from=previous_from,
        previous_to=previous_to,
        generated_at=datetime.now(LOCAL),
        received=Count(current=now.received, previous=before.received),
        decided=Count(current=now.decided, previous=before.decided),
        closed=Count(current=now.closed, previous=before.closed),
        escalated=Count(current=now.escalated, previous=before.escalated),
        overdue_now=cases._count(db, *cases._in_area(officer), cases.overdue()),
        average_decide_days=Measure(current=now.average_decide_days, previous=before.average_decide_days),
        on_time_percent=Measure(current=now.on_time_percent, previous=before.on_time_percent),
        by_category=_rows(now.categories, before.categories),
        by_severity=_rows(now.severities, before.severities, keep_order=True),
        by_outcome=_rows(now.outcomes, before.outcomes, label=_outcome),
        by_action=_rows(now.actions, before.actions, label=_words),
    )


# ---------------------------------------------------------------- downloads


def _record(db: Session, officer: Principal, fmt: str, date_from: date, date_to: date) -> None:
    audit_service.record(
        db,
        officer,
        action="report.export",
        entity_type="report",
        entity_id=None,
        details={"report": "l2_area", "format": fmt, "area_id": officer.area_id, "date_from": date_from.isoformat(), "date_to": date_to.isoformat()},
    )
    db.commit()


def _table(data: AreaReportOut) -> list[tuple[str, str, Any, Any]]:
    """The report as rows of (section, item, this period, previous period), the shape of the CSV and the PDF."""
    figures = [
        ("Received", data.received),
        ("Decided", data.decided),
        ("Closed", data.closed),
        ("Escalated to Level 3", data.escalated),
    ]
    rows: list[tuple[str, str, Any, Any]] = [("Summary", name, f.current, f.previous) for name, f in figures]
    rows += [
        ("Summary", "Overdue now", data.overdue_now, ""),
        ("Summary", "Average days to decide", _blank(data.average_decide_days.current), _blank(data.average_decide_days.previous)),
        ("Summary", "Decided on time (%)", _blank(data.on_time_percent.current), _blank(data.on_time_percent.previous)),
    ]
    for section, breakdown in (
        ("By category", data.by_category),
        ("By severity", data.by_severity),
        ("By decision outcome", data.by_outcome),
        ("Actions taken", data.by_action),
    ):
        rows += [(section, r.label, r.current, r.previous) for r in breakdown]
    return rows


def _blank(value: float | None) -> Any:
    return "" if value is None else value


def export_csv(db: Session, officer: Principal, date_from: date, date_to: date) -> str:
    data = report(db, officer, date_from, date_to)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Section", "Item", "This period", "Previous period"])
    writer.writerow(["Period", "Area", data.area, ""])
    writer.writerow(["Period", "From and to", f"{data.date_from} to {data.date_to}", f"{data.previous_from} to {data.previous_to}"])
    for section, item, current, previous in _table(data):
        writer.writerow([safe_cell(section), safe_cell(item), current, previous])
    _record(db, officer, "csv", date_from, date_to)
    return out.getvalue()


def export_pdf(db: Session, officer: Principal, date_from: date, date_to: date) -> bytes:
    data = report(db, officer, date_from, date_to)
    pdf = report_pdf.render(data, _table(data))
    _record(db, officer, "pdf", date_from, date_to)
    return pdf
