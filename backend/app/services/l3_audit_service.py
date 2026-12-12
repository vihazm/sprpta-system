"""The audit trail viewer for Level 3 (UC-L3-05, F-33): a read-only, filtered view of audit_log, newest first.

Nothing here writes. The table is append-only in the database, and no route can change or delete an entry.
"""

from datetime import date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.timezone import LOCAL
from app.models import AuditLog, Complaint, User
from app.schemas.l3_audit import AuditEntry, AuditPage
from app.schemas.statistics import Option

PAGE_SIZE = 25


def _conditions(
    *, user_id: int | None, case: str, action: str | None, date_from: date | None, date_to: date | None
) -> list:
    conditions = []
    if user_id:
        conditions.append(AuditLog.actor_user_id == user_id)
    if case.strip():
        conditions.append(Complaint.reference_number.icontains(case.strip(), autoescape=True))
    if action:
        conditions.append(AuditLog.action == action)
    if date_from:
        conditions.append(AuditLog.occurred_at >= datetime.combine(date_from, time(), LOCAL))
    if date_to:
        conditions.append(AuditLog.occurred_at < datetime.combine(date_to + timedelta(days=1), time(), LOCAL))
    return conditions


def list_entries(
    db: Session, *, user_id: int | None, case: str, action: str | None, date_from: date | None, date_to: date | None,
    page: int,
) -> AuditPage:
    conditions = _conditions(user_id=user_id, case=case, action=action, date_from=date_from, date_to=date_to)
    joined = AuditLog.__table__.outerjoin(Complaint, Complaint.id == AuditLog.complaint_id)

    total = db.scalar(select(func.count()).select_from(joined).where(*conditions)) or 0
    page = min(page, max(1, -(-total // PAGE_SIZE)))  # a page past the end shows the last one
    rows = db.execute(
        select(AuditLog, User.full_name, Complaint.reference_number, Complaint.escalated_at)
        .outerjoin(User, User.id == AuditLog.actor_user_id)
        .outerjoin(Complaint, Complaint.id == AuditLog.complaint_id)
        .where(*conditions)
        .order_by(AuditLog.id.desc())
        .limit(PAGE_SIZE)
        .offset((page - 1) * PAGE_SIZE)
    ).all()

    users = db.execute(
        select(User.id, User.full_name)
        .where(User.id.in_(select(AuditLog.actor_user_id).distinct()))
        .order_by(User.full_name)
    ).all()
    actions = db.scalars(select(AuditLog.action).distinct().order_by(AuditLog.action)).all()

    return AuditPage(
        items=[
            AuditEntry(
                id=a.id,
                occurred_at=a.occurred_at,
                actor_name=name,
                actor_role=a.actor_role,
                action=a.action,
                entity_type=a.entity_type,
                entity_id=a.entity_id,
                complaint_id=a.complaint_id,
                reference_number=reference,
                openable=escalated_at is not None,
                from_status=a.from_status.value if a.from_status else None,
                to_status=a.to_status.value if a.to_status else None,
                reason=a.reason,
            )
            for a, name, reference, escalated_at in rows
        ],
        total=total,
        page=page,
        page_size=PAGE_SIZE,
        users=[Option(id=i, name=n) for i, n in users],
        actions=list(actions),
    )
