"""The history of one complaint for Level 1: its audit events, and the events of the officer's own stored intakes
linked to it. Read-only: the audit log itself is append-only and nothing here can change it."""

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.models import AuditLog, ComplaintIntake, User
from app.schemas.l1_review import HistoryEvent, HistoryPage
from app.services.auth_service import Principal
from app.services.complaint_intake_service import find_complaint

PAGE_SIZE = 50


def history(db: Session, principal: Principal, complaint_id: int, page: int) -> HistoryPage:
    complaint = find_complaint(db, complaint_id)
    # Intake events carry the officer's own corrections, so only the officer's own intakes are included.
    mine = select(ComplaintIntake.id).where(ComplaintIntake.complaint_id == complaint.id, ComplaintIntake.created_by == principal.id)
    where = or_(
        AuditLog.complaint_id == complaint.id,
        and_(AuditLog.entity_type == "complaint_intake", AuditLog.entity_id.in_(mine)),
    )
    total = db.scalar(select(func.count()).select_from(AuditLog).where(where)) or 0
    rows = db.execute(
        select(AuditLog, User.full_name)
        .outerjoin(User, User.id == AuditLog.actor_user_id)
        .where(where)
        .order_by(AuditLog.id)
        .limit(PAGE_SIZE)
        .offset((page - 1) * PAGE_SIZE)
    ).all()
    return HistoryPage(
        items=[
            HistoryEvent(
                id=row.id,
                action=row.action,
                occurred_at=row.occurred_at.isoformat(),
                actor=name if row.actor_user_id else "Complainant",
                actor_role=row.actor_role,
                from_status=row.from_status.value if row.from_status else None,
                to_status=row.to_status.value if row.to_status else None,
                reason=row.reason,
                details=row.details,
            )
            for row, name in rows
        ],
        total=total,
        page=page,
        page_size=PAGE_SIZE,
    )
