"""Recommendation management for Level 3: /api/l3/recommendations (Level 3 only).

The register is the Level 2 handler, since both levels see every recommendation. Only Level 3 changes a status.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path
from sqlalchemy.orm import Session

from app.api.deps import error, get_current_principal, require_roles
from app.api.routes import l2_recommendations
from app.db.session import get_db
from app.schemas.admin_users import MAX_ID
from app.schemas.l2_recommendations import RecommendationPage
from app.schemas.l3_recommendations import L3RecommendationDetail, StatusBody
from app.services import l3_recommendation_service as recommendations
from app.services.auth_service import Principal
from app.services.complaint_intake_service import ComplaintError

router = APIRouter(
    prefix="/api/l3/recommendations",
    tags=["l3"],
    dependencies=[Depends(require_roles("l3")), Depends(l2_recommendations._no_store)],
)

RecommendationId = Annotated[int, Path(ge=1, le=MAX_ID)]

router.add_api_route("", l2_recommendations.list_recommendations, methods=["GET"], response_model=RecommendationPage)


@router.get("/{recommendation_id}", response_model=L3RecommendationDetail)
def get_recommendation(recommendation_id: RecommendationId, db: Session = Depends(get_db)) -> L3RecommendationDetail:
    try:
        return recommendations.get_recommendation(db, recommendation_id)
    except ComplaintError as exc:
        raise error(exc.status, exc.code, exc.message) from None


@router.put("/{recommendation_id}/status", response_model=L3RecommendationDetail)
def change_status(
    recommendation_id: RecommendationId,
    body: StatusBody,
    user: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> L3RecommendationDetail:
    try:
        return recommendations.change_status(db, user, recommendation_id, body.status)
    except ComplaintError as exc:
        raise error(exc.status, exc.code, exc.message) from None
