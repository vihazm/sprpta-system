"""My Work: the cases a ground staff member marked done, to look back on and to report as a monthly summary.

Only their own. A case someone else carried out never appears, not even in the counts, and like the rest of the
ground staff portal nothing here is about the complainant.
"""

from datetime import datetime

from sqlalchemy import ColumnElement, Select, and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.enums import ComplaintStatus, DecisionAction
from app.core.timezone import LOCAL, LOCAL_TIMEZONE
from app.models import (
    Area,
    CaseDecision,
    Complaint,
    ComplaintAttachment,
    ImplementationRecord,
    SolutionDocument,
    Vehicle,
)
from app.schemas.is_cases import (
    HandledCase,
    HandledCounts,
    HandledFilter,
    HandledPage,
    HandledPeriod,
    HandledSort,
    WorkedMonth,
    WorkRow,
)
from app.services import audit_service, work_summary_pdf
from app.services.auth_service import Principal
from app.services.complaint_intake_service import ComplaintError
from app.services.is_case_service import ACTION_LABEL, LABEL, PROOF

PAGE_SIZE = 10

_proof_files = (
    select(func.count())
    .select_from(ComplaintAttachment)
    .where(
        ComplaintAttachment.complaint_id == Complaint.id,
        ComplaintAttachment.description == PROOF,
        ComplaintAttachment.removed_at.is_(None),
    )
    .correlate(Complaint)
    .scalar_subquery()
)
_vehicle = func.coalesce(Vehicle.vehicle_number, Complaint.vehicle_number_entered)

FILTERS: dict[HandledFilter, ColumnElement[bool]] = {
    "waiting": Complaint.status == ComplaintStatus.DONE_AWAITING_APPROVAL,
    "closed": Complaint.status == ComplaintStatus.CLOSED,
    # Proof can only be added until the approval, so a closed case without any is not something to act on.
    "no_proof": and_(Complaint.status == ComplaintStatus.DONE_AWAITING_APPROVAL, _proof_files == 0),
}
SORTS: dict[HandledSort, tuple] = {
    "newest": (ImplementationRecord.done_at.desc(), Complaint.id.desc()),
    "oldest": (ImplementationRecord.done_at, Complaint.id),
    "approved": (ImplementationRecord.approved_at.desc().nulls_last(), Complaint.id.desc()),
    "reference": (Complaint.reference_number, Complaint.id),
}


def _handled(query: Select, staff: Principal) -> Select:
    return (
        query.select_from(ImplementationRecord)
        .join(Complaint, Complaint.id == ImplementationRecord.complaint_id)
        .join(CaseDecision, CaseDecision.complaint_id == Complaint.id)
        .outerjoin(Vehicle, Vehicle.id == Complaint.vehicle_id)
        .outerjoin(Area, Area.id == Complaint.area_id)
        .where(
            ImplementationRecord.done_by_user_id == staff.id,
            Complaint.status.in_((ComplaintStatus.DONE_AWAITING_APPROVAL, ComplaintStatus.CLOSED)),
        )
    )


def _month_start(now: datetime) -> datetime:
    return now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def _next_month(month: datetime) -> datetime:
    return month.replace(year=month.year + 1, month=1) if month.month == 12 else month.replace(month=month.month + 1)


def _in_period(period: HandledPeriod) -> list[ColumnElement[bool]]:
    """By the day the work was carried out, in Sri Lankan time."""
    month = _month_start(datetime.now(LOCAL))
    if period == "month":
        return [ImplementationRecord.done_at >= month]
    if period == "last_month":
        before = month.replace(year=month.year - 1, month=12) if month.month == 1 else month.replace(month=month.month - 1)
        return [ImplementationRecord.done_at >= before, ImplementationRecord.done_at < month]
    if period == "year":
        return [ImplementationRecord.done_at >= month.replace(month=1)]
    return []


def _matching(term: str) -> list[ColumnElement[bool]]:
    term = term.strip()
    if not term:
        return []
    columns = (Complaint.reference_number, Complaint.subject, _vehicle, ImplementationRecord.done_note)
    return [or_(*(column.icontains(term, autoescape=True) for column in columns))]


def _counts(db: Session, staff: Principal, where: list[ColumnElement[bool]]) -> HandledCounts:
    row = db.execute(
        _handled(
            select(
                func.count().label("all"),
                *(func.count().filter(condition).label(name) for name, condition in FILTERS.items()),
            ),
            staff,
        ).where(*where)
    ).one()
    return HandledCounts(**row._mapping)


def _months(db: Session, staff: Principal) -> list[WorkedMonth]:
    month = func.to_char(func.timezone(LOCAL_TIMEZONE, ImplementationRecord.done_at), "YYYY-MM").label("month")
    rows = db.execute(_handled(select(month, func.count()), staff).group_by(month).order_by(month.desc()))
    return [WorkedMonth(month=key, cases=cases) for key, cases in rows]


def summary_pdf(db: Session, staff: Principal, year_month: str) -> bytes:
    """The person's work of one month ("2026-12") as a PDF. The export is kept in the audit trail."""
    month = datetime.strptime(year_month, "%Y-%m").replace(tzinfo=LOCAL)
    query = (
        _handled(
            select(Complaint, ImplementationRecord, CaseDecision.action, _vehicle, Area.name, _proof_files, SolutionDocument.generated_at),
            staff,
        )
        .join(SolutionDocument, SolutionDocument.id == ImplementationRecord.solution_document_id)
        .where(ImplementationRecord.done_at >= month, ImplementationRecord.done_at < _next_month(month))
        .order_by(*SORTS["oldest"])
    )
    rows = [
        WorkRow(
            reference_number=c.reference_number,
            action=ACTION_LABEL[decided.value],
            vehicle=vehicle,
            area=area,
            decided_on=decided_on,
            carried_out_on=record.done_at,
            approved_on=record.approved_at,
            proof_files=proof_files,
        )
        for c, record, decided, vehicle, area, proof_files, decided_on in db.execute(query)
    ]
    if not rows:
        raise ComplaintError(404, "no_work", "You have no finished cases in that month.")
    content = work_summary_pdf.render(staff.name, month, rows, datetime.now(LOCAL))
    audit_service.record(
        db, staff, action="report.export", entity_type="report", entity_id=None,
        details={"report": "work_summary", "format": "pdf", "month": year_month},
    )
    db.commit()
    return content


def list_handled(
    db: Session,
    staff: Principal,
    *,
    show: HandledFilter | None,
    action: DecisionAction | None,
    period: HandledPeriod,
    search: str,
    sort: HandledSort,
    page: int,
) -> HandledPage:
    where = [*_in_period(period), *_matching(search)]
    if action:
        where.append(CaseDecision.action == action)
    counts = _counts(db, staff, where)
    total = getattr(counts, show or "all")
    page = min(page, max(1, -(-total // PAGE_SIZE)))  # a page past the end shows the last one

    query = _handled(
        select(Complaint, ImplementationRecord, CaseDecision.action, _vehicle, Area.name, _proof_files), staff
    ).where(*where, *([FILTERS[show]] if show else []))
    rows = db.execute(query.order_by(*SORTS[sort]).limit(PAGE_SIZE).offset((page - 1) * PAGE_SIZE))
    return HandledPage(
        items=[
            HandledCase(
                id=c.id,
                reference_number=c.reference_number,
                subject=c.subject,
                status=c.status,
                status_label=LABEL[c.status],
                action=ACTION_LABEL[decided.value],
                vehicle=vehicle,
                area=area,
                carried_out_on=record.done_at,
                approved_on=record.approved_at,
                proof_files=proof_files,
            )
            for c, record, decided, vehicle, area, proof_files in rows
        ],
        total=total,
        page=page,
        page_size=PAGE_SIZE,
        counts=counts,
        overall=_counts(db, staff, []),
        this_month=_counts(db, staff, _in_period("month")).all,
        months=_months(db, staff),
    )
