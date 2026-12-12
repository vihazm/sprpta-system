"""Recommendation management for Level 3 (UC-L3-03): Level 3 is the only role that changes a status.

The list is the Level 2 register (l2_recommendation_service), since both levels see every recommendation. A status
can be changed to any other, as the UI Flow lists no order. Commendation verified is for commendations only, and
it is what makes a commendation count for the commended person's rating, so the date is kept.
"""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import RecommendationStatus, RecommendationType
from app.core.timezone import LOCAL
from app.models import AuditLog, Recommendation, User
from app.schemas.l3_recommendations import L3RecommendationDetail, RecommendationEvent
from app.services import audit_service, l2_recommendation_service, rating_service
from app.services.auth_service import Principal
from app.services.complaint_intake_service import ComplaintError
from app.services.portal_suggestion_service import in_register

STATUS_CHANGE = "recommendation.status_change"


def _history(db: Session, recommendation_id: int) -> list[RecommendationEvent]:
    rows = db.execute(
        select(AuditLog, User.full_name)
        .outerjoin(User, User.id == AuditLog.actor_user_id)
        .where(AuditLog.entity_type == "recommendations", AuditLog.entity_id == recommendation_id)
        .order_by(AuditLog.id.desc())
    ).all()
    events = []
    for entry, name in rows:
        change = (entry.details or {}) if entry.action == STATUS_CHANGE else {}
        events.append(
            RecommendationEvent(
                occurred_at=entry.occurred_at,
                actor_name=name,
                action=entry.action,
                from_status=change.get("from"),
                to_status=change.get("to"),
            )
        )
    return events


def get_recommendation(db: Session, recommendation_id: int) -> L3RecommendationDetail:
    detail = l2_recommendation_service.get_recommendation(db, recommendation_id)
    return L3RecommendationDetail(**detail.model_dump(), history=_history(db, recommendation_id))


def change_status(
    db: Session, principal: Principal, recommendation_id: int, status: RecommendationStatus
) -> L3RecommendationDetail:
    r = db.scalar(select(Recommendation).where(Recommendation.id == recommendation_id, in_register()).with_for_update())
    if r is None:
        raise ComplaintError(404, "not_found", "That recommendation does not exist.")
    if status == RecommendationStatus.COMMENDATION_VERIFIED and r.recommendation_type != RecommendationType.COMMENDATION:
        raise ComplaintError(422, "not_a_commendation", "Only a commendation can be verified.")

    if status != r.status:
        previous = r.status
        now = datetime.now(LOCAL)
        r.status = status
        r.status_changed_by_user_id = principal.id
        r.status_changed_at = now
        r.verified_at = now if status == RecommendationStatus.COMMENDATION_VERIFIED else None
        if RecommendationStatus.COMMENDATION_VERIFIED in (previous, status):
            db.flush()
            rating_service.record_snapshot(db, r.subject_person_id, "commendation_verified")
        audit_service.record(
            db, principal, action=STATUS_CHANGE, entity_type="recommendations", entity_id=r.id,
            details={"from": previous.value, "to": status.value},
        )
        db.commit()
    return get_recommendation(db, recommendation_id)
