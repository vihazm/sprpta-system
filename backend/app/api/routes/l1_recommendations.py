"""The Level 1 recommendation form: /api/l1/recommendations (office staff only).

There is deliberately no way to read one back: L1 cannot view a recommendation after entry.
The only ones L1 reads are portal suggestions still waiting for its check (/portal), which are not in the register yet.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response, status
from sqlalchemy.orm import Session

from app.api.deps import error, get_current_principal, require_roles
from app.db.session import get_db
from app.schemas.admin_users import MAX_ID
from app.schemas.l1_recommendations import RecommendationForm, RecommendationSaved
from app.schemas.portal_suggestions import AcceptBody, RejectSuggestionBody, SuggestionToCheck
from app.services import portal_suggestion_service, recommendation_service
from app.services.auth_service import Principal
from app.services.complaint_intake_service import ComplaintError

router = APIRouter(prefix="/api/l1/recommendations", tags=["l1"], dependencies=[Depends(require_roles("l1"))])


@router.post("", response_model=RecommendationSaved, status_code=201)
def create_recommendation(
    body: RecommendationForm, user: Principal = Depends(get_current_principal), db: Session = Depends(get_db)
) -> RecommendationSaved:
    try:
        return recommendation_service.create_recommendation(db, user, body)
    except ComplaintError as exc:
        raise error(exc.status, exc.code, exc.message) from None


# ---------------------------------------------------------------- portal suggestions waiting for the check

SuggestionId = Annotated[int, Path(ge=1, le=MAX_ID)]


@router.get("/portal", response_model=list[SuggestionToCheck])
def portal_suggestions(response: Response, db: Session = Depends(get_db)) -> list[SuggestionToCheck]:
    response.headers["Cache-Control"] = "no-store"
    return portal_suggestion_service.list_waiting(db)


@router.post("/portal/{suggestion_id}/accept", status_code=status.HTTP_204_NO_CONTENT)
def accept_portal_suggestion(
    suggestion_id: SuggestionId,
    body: AcceptBody,
    user: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> Response:
    try:
        portal_suggestion_service.accept(db, user, suggestion_id, body)
    except ComplaintError as exc:
        raise error(exc.status, exc.code, exc.message) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/portal/{suggestion_id}/reject", status_code=status.HTTP_204_NO_CONTENT)
def reject_portal_suggestion(
    suggestion_id: SuggestionId,
    body: RejectSuggestionBody,
    user: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> Response:
    try:
        portal_suggestion_service.reject(db, user, suggestion_id, body)
    except ComplaintError as exc:
        raise error(exc.status, exc.code, exc.message) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
