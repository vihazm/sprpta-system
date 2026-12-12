"""Suggestions from the complainant portal: improvement suggestions and commendations.

The flow follows the portal complaint (F-06 to F-08) and the recommendation register (UC-L1-11, UC-L2-08, UC-L3-03):

1. The complainant sends one. It is saved as a recommendation with no staff author, waiting for the Level 1 check.
2. Level 1 checks it, as every portal submission is checked (the guard against fake accounts and spam):
   - accept: it joins the register as New, with the Portal medium; for a commendation Level 1 picks the person
     from the records, using what the complainant wrote about them;
   - reject: it is closed as not accepted, with a reason.
3. From then on Level 2 and Level 3 see it, and only Level 3 changes its status.

The complainant only ever sees four simple steps, never the staff who handled it.
"""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import RecommendationStatus, RecommendationType
from app.core.timezone import LOCAL
from app.models import ComplainantAccount, ComplaintMedium, Person, Recommendation
from app.schemas.portal_suggestions import (
    AcceptBody,
    PortalSuggestion,
    RejectSuggestionBody,
    SuggestionForm,
    SuggestionToCheck,
)
from app.services import audit_service
from app.services.auth_service import Principal
from app.services.complaint_intake_service import ComplaintError, must_exist

LIST_LIMIT = 200
WAITING_LIMIT = 10  # suggestions one account may have waiting for the check at the same time (a spam guard)

# Register status to (step, label, outcome) as the complainant sees it.
_SHOWN = {
    RecommendationStatus.NEW: (2, "Received", "open"),
    RecommendationStatus.ACKNOWLEDGED: (2, "Acknowledged", "open"),
    RecommendationStatus.UNDER_CONSIDERATION: (3, "Under consideration", "open"),
    RecommendationStatus.ACCEPTED_IMPLEMENTED: (4, "Accepted", "accepted"),
    RecommendationStatus.COMMENDATION_VERIFIED: (4, "Commendation verified", "accepted"),
    RecommendationStatus.DECLINED: (4, "Closed", "closed"),
}
WAITING_LABEL = "Submitted (awaiting Level 1 check)"
REJECTED_LABEL = "Closed (not accepted)"


def in_register():
    """The condition that keeps waiting, rejected and deleted portal suggestions out of the staff register."""
    return Recommendation.entered_by_user_id.is_not(None)


def _waiting(r: Recommendation) -> bool:
    return r.entered_by_user_id is None and r.rejected_at is None and r.withdrawn_at is None


# ---------------------------------------------------------------- the complainant


def _out(r: Recommendation) -> PortalSuggestion:
    if r.rejected_at is not None:
        step, label, outcome = 4, REJECTED_LABEL, "not_accepted"
    elif r.entered_by_user_id is None:
        step, label, outcome = 1, WAITING_LABEL, "open"
    else:
        step, label, outcome = _SHOWN[r.status]
    dates: list[datetime | None] = [r.created_at, r.checked_at, None, None]
    if r.rejected_at is not None:
        dates[3] = r.rejected_at
    elif step >= 3:
        dates[step - 1] = r.status_changed_at
    return PortalSuggestion(
        id=r.id,
        recommendation_type=r.recommendation_type,
        title=r.title,
        details=r.details,
        person_note=r.person_note,
        submitted_at=r.created_at,
        step=step,
        status_label=label,
        outcome=outcome,
        step_dates=dates,
        can_delete=_waiting(r),
    )


def _own(db: Session, principal: Principal, suggestion_id: int, *, lock: bool = False) -> Recommendation:
    """The caller's own suggestion. Someone else's, a deleted one and a missing one all look the same: not found."""
    query = select(Recommendation).where(
        Recommendation.id == suggestion_id,
        Recommendation.complainant_account_id == principal.id,
        Recommendation.withdrawn_at.is_(None),
    )
    r = db.scalar(query.with_for_update() if lock else query)
    if r is None:
        raise ComplaintError(404, "not_found", "That suggestion does not exist.")
    return r


def list_own(db: Session, principal: Principal) -> list[PortalSuggestion]:
    rows = db.scalars(
        select(Recommendation)
        .where(Recommendation.complainant_account_id == principal.id, Recommendation.withdrawn_at.is_(None))
        .order_by(Recommendation.id.desc())
        .limit(LIST_LIMIT)
    )
    return [_out(r) for r in rows]


def get_own(db: Session, principal: Principal, suggestion_id: int) -> PortalSuggestion:
    return _out(_own(db, principal, suggestion_id))


def submit(db: Session, principal: Principal, data: SuggestionForm) -> PortalSuggestion:
    """Save a new suggestion, waiting for the Level 1 check."""
    account = db.get(ComplainantAccount, principal.id)
    if account is None:
        raise ComplaintError(503, "portal_unavailable", "The portal cannot take suggestions right now.")
    waiting = db.scalar(
        select(func.count())
        .select_from(Recommendation)
        .where(
            Recommendation.complainant_account_id == account.id,
            Recommendation.entered_by_user_id.is_(None),
            Recommendation.rejected_at.is_(None),
            Recommendation.withdrawn_at.is_(None),
        )
    )
    if waiting >= WAITING_LIMIT:
        raise ComplaintError(
            429, "too_many_waiting", "You already have several suggestions waiting. Please wait until SPRPTA has checked them."
        )

    commendation = data.recommendation_type == RecommendationType.COMMENDATION
    note = (data.person_note or "").strip() or None
    if commendation and note is None:
        raise ComplaintError(422, "person_required", "Say who you would like to praise.")
    suggestion = Recommendation(
        recommendation_type=data.recommendation_type,
        title=data.title.strip(),
        details=data.details.strip(),
        person_note=note if commendation else None,  # only a commendation names a person
        received_date=datetime.now(LOCAL).date(),
        complainant_account_id=account.id,
    )
    db.add(suggestion)
    db.flush()
    audit_service.record(
        db, principal, action="recommendation.submit_portal", entity_type="recommendations", entity_id=suggestion.id,
        details={"recommendation_type": data.recommendation_type.value},
    )
    db.commit()
    return _out(suggestion)


def withdraw(db: Session, principal: Principal, suggestion_id: int) -> None:
    """Delete a suggestion Level 1 has not checked yet. The row stays, marked withdrawn, with its audit trail."""
    r = _own(db, principal, suggestion_id, lock=True)
    if not _waiting(r):
        raise ComplaintError(
            409, "already_checked", "SPRPTA has already checked this suggestion, so it can no longer be deleted."
        )
    r.withdrawn_at = datetime.now(LOCAL)
    audit_service.record(
        db, principal, action="recommendation.withdraw_portal", entity_type="recommendations", entity_id=r.id,
        reason="Deleted by the complainant",
    )
    db.commit()


# ---------------------------------------------------------------- the Level 1 check


def _waiting_query():
    return select(Recommendation).where(
        Recommendation.complainant_account_id.is_not(None),
        Recommendation.entered_by_user_id.is_(None),
        Recommendation.rejected_at.is_(None),
        Recommendation.withdrawn_at.is_(None),
    )


def count_waiting(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(_waiting_query().subquery()))


def list_waiting(db: Session) -> list[SuggestionToCheck]:
    rows = db.execute(
        _waiting_query()
        .add_columns(ComplainantAccount)
        .join(ComplainantAccount, ComplainantAccount.id == Recommendation.complainant_account_id)
        .order_by(Recommendation.created_at, Recommendation.id)
        .limit(LIST_LIMIT)
    ).all()
    return [
        SuggestionToCheck(
            id=r.id,
            recommendation_type=r.recommendation_type,
            title=r.title,
            details=r.details,
            person_note=r.person_note,
            complainant=account.display_name,
            contact=account.phone or account.email,
            submitted_at=r.created_at,
        )
        for r, account in rows
    ]


def _waiting_one(db: Session, suggestion_id: int) -> Recommendation:
    r = db.scalar(_waiting_query().where(Recommendation.id == suggestion_id).with_for_update())
    if r is None:
        raise ComplaintError(404, "not_found", "That suggestion is not waiting for a check. It may have been handled already.")
    return r


def accept(db: Session, principal: Principal, suggestion_id: int, data: AcceptBody) -> None:
    """Put the suggestion into the register as New. A commendation needs the person, picked from the records."""
    r = _waiting_one(db, suggestion_id)
    commendation = r.recommendation_type == RecommendationType.COMMENDATION
    if commendation and data.subject_person_id is None:
        raise ComplaintError(422, "person_required", "Choose the person who is being commended.")
    person_id = data.subject_person_id if commendation else None
    must_exist(db, Person, person_id, "person")
    portal = db.scalar(select(ComplaintMedium).where(ComplaintMedium.is_system, ComplaintMedium.name == "Portal"))
    r.subject_person_id = person_id
    r.medium_id = portal.id if portal else None
    r.entered_by_user_id = principal.id
    r.checked_at = datetime.now(LOCAL)
    audit_service.record(
        db, principal, action="recommendation.accept_portal", entity_type="recommendations", entity_id=r.id,
        details={"recommendation_type": r.recommendation_type.value},
    )
    db.commit()


def reject(db: Session, principal: Principal, suggestion_id: int, data: RejectSuggestionBody) -> None:
    r = _waiting_one(db, suggestion_id)
    r.rejected_at = datetime.now(LOCAL)
    r.rejection_reason = data.reason.strip()
    audit_service.record(
        db, principal, action="recommendation.reject_portal", entity_type="recommendations", entity_id=r.id,
        reason=r.rejection_reason,
    )
    db.commit()
