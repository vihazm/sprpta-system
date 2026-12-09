"""The Level 3 chairman's escalated cases and dashboard (UC-L3-01, UC-L3-02).

Level 3 works on the cases escalated to it and keeps seeing them after it has decided them. Opening a case, deciding it,
creating the solution document and approving use the same steps as Level 2 (l2_case_service finds cases by role).

Overdue follows the same rule as at Level 2, with Level 3's stages for its own cases: decide-by while a case is
Escalated and close-by once Level 3 has decided it. On the dashboard it is counted for every case in the system.
"""

from datetime import datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.enums import ComplaintStatus, RecommendationStatus
from app.core.timezone import LOCAL
from app.models import Area, AuditLog, Complaint, Escalation, Recommendation, Severity, User
from app.schemas.l3_cases import (
    ActivityEntry,
    L3CasePage,
    L3CaseRow,
    L3DashboardOut,
    L3View,
    MonthFigures,
    RecommendationSummary,
)
from app.services import l2_recommendation_service
from app.services.l2_case_service import FILE_VIEWS, SEVERITY_RANKS, due_at, due_kind, overdue, severity_key
from app.services.portal_suggestion_service import in_register
from app.services.statistics_service import STATUSES

PAGE_SIZE = 10
ESCALATED_TO_ME = Complaint.escalated_at.is_not(None)  # waiting for Level 3, or already decided by it
DECIDED = (
    ComplaintStatus.AWAITING_IMPLEMENTATION,
    ComplaintStatus.DONE_AWAITING_APPROVAL,
    ComplaintStatus.CLOSED,
)


def _overdue_anywhere():
    return or_(overdue(), overdue(level3=True))


def _due():
    """The time target of the case's current stage, whichever level owns it now (the two never apply together)."""
    return func.coalesce(due_at(), due_at(level3=True))


def _count(db: Session, *conditions) -> int:
    query = select(func.count()).select_from(Complaint).join(Severity, Severity.id == Complaint.severity_id)
    return db.scalar(query.where(*conditions)) or 0


def _rows(db: Session, conditions: list, *, limit: int, offset: int = 0) -> list[L3CaseRow]:
    due = _due()
    rows = db.execute(
        select(Complaint, Severity.rank, due, Area.name, Escalation.reason, User.full_name)
        .join(Severity, Severity.id == Complaint.severity_id)
        .outerjoin(Area, Area.id == Complaint.area_id)
        .outerjoin(Escalation, Escalation.complaint_id == Complaint.id)
        .outerjoin(User, User.id == Escalation.escalated_by_user_id)
        .where(*conditions)
        .order_by(_overdue_anywhere().desc(), due.asc().nulls_last(), Severity.rank, Complaint.id)
        .limit(limit)
        .offset(offset)
    ).all()
    now = datetime.now(LOCAL)
    return [
        L3CaseRow(
            id=c.id,
            reference_number=c.reference_number,
            status=c.status,
            subject=c.subject,
            vehicle_number=c.vehicle_number_entered,
            severity=severity_key(rank),
            forwarded_at=c.forwarded_at,
            due_kind=due_kind(c, level3=c.escalated_at is not None),
            due_at=due,
            overdue=due is not None and due < now,
            area=area,
            escalated_at=c.escalated_at,
            escalated_by=escalated_by,
            reason=reason,
            openable=c.escalated_at is not None,
        )
        for c, rank, due, area, reason, escalated_by in rows
    ]


# ---------------------------------------------------------------- escalated cases


def list_cases(db: Session, *, view: L3View | None, severity: str | None, search: str, page: int) -> L3CasePage:
    """The cases escalated to Level 3 (UI-L3-03), the ones waiting first, searchable and filterable."""
    base = [ESCALATED_TO_ME]
    if severity:
        base.append(Severity.rank == SEVERITY_RANKS[severity])
    term = search.strip()
    if term:
        base.append(
            or_(
                Complaint.reference_number.icontains(term, autoescape=True),
                Complaint.subject.icontains(term, autoescape=True),
                Complaint.vehicle_number_entered.icontains(term, autoescape=True),
            )
        )
    waiting = Complaint.status == ComplaintStatus.ESCALATED
    decided = Complaint.status.in_(DECIDED)
    counts = {
        "waiting": _count(db, *base, waiting),
        "decided": _count(db, *base, decided),
        "overdue": _count(db, *base, _overdue_anywhere()),
        "all": _count(db, *base),
    }
    if view:
        base.append({"waiting": waiting, "decided": decided, "overdue": _overdue_anywhere()}[view])

    total = counts[view] if view else counts["all"]
    page = min(page, max(1, -(-total // PAGE_SIZE)))  # a page past the end shows the last one
    items = _rows(db, base, limit=PAGE_SIZE, offset=(page - 1) * PAGE_SIZE)
    return L3CasePage(items=items, total=total, page=page, page_size=PAGE_SIZE, counts=counts)


# ---------------------------------------------------------------- dashboard


def _recommendations(db: Session) -> RecommendationSummary:
    rows = db.execute(select(Recommendation.status, func.count()).where(in_register()).group_by(Recommendation.status)).all()
    counts = {status.value: 0 for status in RecommendationStatus}
    counts.update({status.value: n for status, n in rows})
    counts["all"] = sum(counts.values())
    return RecommendationSummary(counts=counts, latest=l2_recommendation_service.latest(db, limit=4))


def _activity(db: Session, *, limit: int) -> list[ActivityEntry]:
    rows = db.execute(
        select(AuditLog, User.full_name, Complaint.reference_number)
        .outerjoin(User, User.id == AuditLog.actor_user_id)
        .outerjoin(Complaint, Complaint.id == AuditLog.complaint_id)
        .where(AuditLog.action.not_in(FILE_VIEWS))
        .order_by(AuditLog.id.desc())
        .limit(limit)
    ).all()
    return [
        ActivityEntry(
            occurred_at=a.occurred_at,
            actor_name=name,
            actor_role=a.actor_role,
            action=a.action,
            reference_number=reference,
            to_status=a.to_status.value if a.to_status else None,
        )
        for a, name, reference in rows
    ]


def dashboard(db: Session) -> L3DashboardOut:
    """System-wide figures from SQL: every case that has been registered, whichever area or level holds it."""
    registered = [Complaint.registered_at.is_not(None)]
    month = datetime.now(LOCAL).replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    by_status = dict(
        db.execute(select(Complaint.status, func.count()).where(*registered).group_by(Complaint.status)).all()
    )
    counts = {status.value: by_status.get(status, 0) for status in STATUSES}
    counts["all"] = sum(counts.values())
    counts["overdue"] = _count(db, *registered, _overdue_anywhere())

    waiting = [ESCALATED_TO_ME, Complaint.status == ComplaintStatus.ESCALATED]
    return L3DashboardOut(
        counts=counts,
        month=MonthFigures(
            received=_count(db, Complaint.registered_at >= month),
            closed=_count(db, Complaint.closed_at >= month),
            overdue=counts["overdue"],
        ),
        escalated=_rows(db, waiting, limit=5),
        overdue=_rows(db, [*registered, _overdue_anywhere()], limit=5),
        overdue_at_level2=_count(db, *registered, overdue()),
        recommendations=_recommendations(db),
        activity=_activity(db, limit=8),
    )
