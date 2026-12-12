"""Staff ratings for Level 3: /api/l3/ratings, and their appeals under /api/l3/appeals (Level 3 only).

Ratings are read-only here: they follow from the decided complaints and verified commendations. The one way
Level 3 changes a rating is by resolving an appeal.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query
from sqlalchemy.orm import Session

from app.api.deps import error, get_current_principal, require_roles
from app.api.routes import l2_cases
from app.core.enums import AppealStatus, PersonType, RatingBand
from app.db.session import get_db
from app.schemas.admin_users import MAX_ID, NoNul
from app.schemas.l3_ratings import AppealBody, AppealPage, AppealRow, PersonRating, RatingPage, ResolveBody
from app.services import l3_appeal_service as appeals
from app.services import l3_rating_service as ratings
from app.services.auth_service import Principal
from app.services.complaint_intake_service import ComplaintError

guard = [Depends(require_roles("l3")), Depends(l2_cases._no_store)]
router = APIRouter(prefix="/api/l3/ratings", tags=["l3"], dependencies=guard)
appeals_router = APIRouter(prefix="/api/l3/appeals", tags=["l3"], dependencies=guard)

Id = Annotated[int, Path(ge=1, le=MAX_ID)]


@router.get("", response_model=RatingPage)
def list_ratings(
    search: Annotated[str, NoNul, Query(max_length=120)] = "",
    person_type: PersonType | None = None,
    band: RatingBand | None = None,
    page: int = Query(1, ge=1),
    db: Session = Depends(get_db),
) -> RatingPage:
    return ratings.list_ratings(db, search=search, person_type=person_type, band=band, page=page)


@router.get("/{person_id}", response_model=PersonRating)
def person_rating(person_id: Id, db: Session = Depends(get_db)) -> PersonRating:
    try:
        return ratings.person_rating(db, person_id)
    except ComplaintError as exc:
        raise error(exc.status, exc.code, exc.message) from None


@appeals_router.get("", response_model=AppealPage)
def list_appeals(status: AppealStatus | None = None, db: Session = Depends(get_db)) -> AppealPage:
    return appeals.list_appeals(db, status)


@appeals_router.post("", response_model=AppealRow, status_code=201)
def lodge_appeal(
    body: AppealBody, user: Principal = Depends(get_current_principal), db: Session = Depends(get_db)
) -> AppealRow:
    try:
        return appeals.lodge(db, user, body)
    except ComplaintError as exc:
        raise error(exc.status, exc.code, exc.message) from None


@appeals_router.get("/{appeal_id}", response_model=AppealRow)
def get_appeal(appeal_id: Id, db: Session = Depends(get_db)) -> AppealRow:
    try:
        return appeals.get_appeal(db, appeal_id)
    except ComplaintError as exc:
        raise error(exc.status, exc.code, exc.message) from None


@appeals_router.put("/{appeal_id}/resolve", response_model=AppealRow)
def resolve_appeal(
    appeal_id: Id, body: ResolveBody, user: Principal = Depends(get_current_principal), db: Session = Depends(get_db)
) -> AppealRow:
    try:
        return appeals.resolve(db, user, appeal_id, body)
    except ComplaintError as exc:
        raise error(exc.status, exc.code, exc.message) from None
