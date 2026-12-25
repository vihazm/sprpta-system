"""Which categories apply to which complaint target: /api/admin/category-targets (admin only)."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.api.deps import error, get_current_principal, require_roles
from app.db.session import get_db
from app.schemas.admin_category_targets import CategoryTargets, CategoryTargetsIn
from app.services import category_target_service as mapping
from app.services.auth_service import Principal

router = APIRouter(
    prefix="/api/admin/category-targets", tags=["admin"], dependencies=[Depends(require_roles("admin"))]
)


@router.get("", response_model=CategoryTargets)
def read(response: Response, db: Session = Depends(get_db)) -> CategoryTargets:
    response.headers["Cache-Control"] = "no-store"
    return mapping.read(db)


@router.put("", response_model=CategoryTargets)
def save(
    body: CategoryTargetsIn, admin: Principal = Depends(get_current_principal), db: Session = Depends(get_db)
) -> CategoryTargets:
    try:
        return mapping.save(db, admin, {t.target_id: t.category_ids for t in body.targets})
    except mapping.UnknownChoice:
        raise error(422, "unknown_choice", "That list has changed. Refresh the page and try again.") from None
