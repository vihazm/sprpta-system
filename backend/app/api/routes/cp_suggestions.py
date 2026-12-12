"""The complainant's own suggestions: /api/cp/suggestions (portal users only).

An improvement suggestion or a commendation waits for the Level 1 check and then joins the recommendation register.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Response, status
from sqlalchemy.orm import Session

from app.api.deps import error, require_roles
from app.db.session import get_db
from app.schemas.admin_users import MAX_ID
from app.schemas.portal_suggestions import PortalSuggestion, SuggestionForm
from app.services import portal_suggestion_service as service
from app.services.auth_service import Principal
from app.services.complaint_intake_service import ComplaintError


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/api/cp/suggestions", tags=["cp"], dependencies=[Depends(_no_store)])

SuggestionId = Annotated[int, Path(ge=1, le=MAX_ID)]
Complainant = Annotated[Principal, Depends(require_roles("cp"))]


@router.get("", response_model=list[PortalSuggestion])
def my_suggestions(principal: Complainant, db: Session = Depends(get_db)) -> list[PortalSuggestion]:
    return service.list_own(db, principal)


@router.post("", response_model=PortalSuggestion, status_code=status.HTTP_201_CREATED)
def submit(body: SuggestionForm, principal: Complainant, db: Session = Depends(get_db)) -> PortalSuggestion:
    try:
        return service.submit(db, principal, body)
    except ComplaintError as exc:
        raise error(exc.status, exc.code, exc.message) from None


@router.get("/{suggestion_id}", response_model=PortalSuggestion)
def one_suggestion(suggestion_id: SuggestionId, principal: Complainant, db: Session = Depends(get_db)) -> PortalSuggestion:
    try:
        return service.get_own(db, principal, suggestion_id)
    except ComplaintError as exc:
        raise error(exc.status, exc.code, exc.message) from None


@router.delete("/{suggestion_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_suggestion(suggestion_id: SuggestionId, principal: Complainant, db: Session = Depends(get_db)) -> Response:
    """Delete a suggestion Level 1 has not checked yet. The record stays in the database, marked as withdrawn."""
    try:
        service.withdraw(db, principal, suggestion_id)
    except ComplaintError as exc:
        raise error(exc.status, exc.code, exc.message) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
