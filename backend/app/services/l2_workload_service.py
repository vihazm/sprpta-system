"""The Level 2 workload and deadline board: what the officer should deal with first today.

Three lists, each limited to the officer's own area: cases still to decide, cases with the ground staff (awaiting
implementation) and cases the ground staff marked done, which the officer must approve. The first two are grouped by
the calendar days left to their time target. The target and the overdue test are the ones in l2_case_service
(`due_at`, `overdue`), so the Cases page, the dashboard and this board always agree. Cases escalated to Level 3 carry
no Level 2 target and are left out, and so are closed cases.
"""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import ComplaintStatus
from app.core.l2_limits import DUE_SOON_DAYS
from app.core.timezone import LOCAL
from app.models import Complaint, ImplementationRecord, Severity
from app.schemas.l2_cases import SeverityFilter, WorkloadGroup, WorkloadOut, WorkloadRow, WorkloadSection
from app.services import l2_case_service as cases
from app.services.auth_service import Principal

FAR = datetime(9999, 1, 1, tzinfo=LOCAL)  # sorts cases without a target last
WEEK_DAYS = 7
GROUP_ORDER = ("overdue", "today", "soon", "week", "later")


def _group(row: WorkloadRow) -> str:
    """Overdue, due today, 1 to DUE_SOON_DAYS days, up to a week, or later."""
    if row.overdue:
        return "overdue"
    left = row.days_left
    if left is None or left > WEEK_DAYS:
        return "later"
    if left <= 0:
        return "today"
    return "soon" if left <= DUE_SOON_DAYS else "week"


def _rows(db: Session, officer: Principal, statuses: tuple[ComplaintStatus, ...], severity: SeverityFilter | None):
    """The area's cases in these statuses, nearest target first (the ones waiting longest first for approval)."""
    due = cases.due_at()
    query = (
        select(Complaint, Severity.rank, due, ImplementationRecord.done_at)
        .join(Severity, Severity.id == Complaint.severity_id)
        .outerjoin(ImplementationRecord, ImplementationRecord.complaint_id == Complaint.id)
        .where(*cases._in_area(officer), Complaint.escalated_at.is_(None), Complaint.status.in_(statuses))
    )
    if severity:
        query = query.where(Severity.rank == cases.SEVERITY_RANKS[severity])
    now = datetime.now(LOCAL)
    return [
        WorkloadRow(
            id=c.id,
            reference_number=c.reference_number,
            status=c.status,
            subject=c.subject,
            vehicle_number=c.vehicle_number_entered,
            severity=cases.severity_key(rank),
            forwarded_at=c.forwarded_at,
            due_kind=cases.due_kind(c),
            due_at=due_at,
            overdue=due_at is not None and due_at < now,
            due_soon=cases.is_due_soon(due_at, now),
            days_left=cases.days_left(due_at, now),
            waiting_since=done_at,
        )
        for c, rank, due_at, done_at in db.execute(query).all()
    ]


def _section(rows: list[WorkloadRow]) -> WorkloadSection:
    rows = sorted(rows, key=lambda r: (r.due_at or FAR, r.id))
    groups = []
    for key in GROUP_ORDER:
        items = [r for r in rows if _group(r) == key]
        if items:
            groups.append(WorkloadGroup(key=key, count=len(items), items=items))
    return WorkloadSection(count=len(rows), groups=groups)


def workload(db: Session, officer: Principal, *, severity: SeverityFilter | None = None) -> WorkloadOut:
    decide = [row for row in _rows(db, officer, cases.DECIDING, severity)]
    implement = [row for row in _rows(db, officer, (ComplaintStatus.AWAITING_IMPLEMENTATION,), severity)]
    approve = [row for row in _rows(db, officer, (ComplaintStatus.DONE_AWAITING_APPROVAL,), severity)]
    approve.sort(key=lambda r: (r.waiting_since or FAR, r.id))  # oldest first
    open_rows = decide + implement
    return WorkloadOut(
        overdue=sum(r.overdue for r in open_rows),
        due_soon=sum(r.due_soon for r in open_rows),
        due_soon_days=DUE_SOON_DAYS,
        with_ground_staff=len(implement),
        waiting_for_approval=len(approve),
        decide=_section(decide),
        implement=_section(implement),
        approve=approve,
    )
