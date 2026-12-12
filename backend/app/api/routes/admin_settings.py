"""Settings: /api/admin/settings (admin only)."""

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.api.deps import error, get_current_principal, require_roles
from app.db.session import get_db
from app.schemas.admin_settings import RatingBody, Settings, TimeTargetsBody
from app.services import settings_service
from app.services.auth_service import Principal
from app.services.settings_service import SettingsError

router = APIRouter(prefix="/api/admin/settings", tags=["admin"], dependencies=[Depends(require_roles("admin"))])


def _fail(exc: SettingsError) -> HTTPException:
    return error(exc.status, exc.code, exc.message)


@router.get("", response_model=Settings)
def get_settings(response: Response, db: Session = Depends(get_db)) -> Settings:
    response.headers["Cache-Control"] = "no-store"
    return settings_service.get_settings(db)


@router.put("/time-targets", response_model=Settings)
def save_time_targets(
    body: TimeTargetsBody, admin: Principal = Depends(get_current_principal), db: Session = Depends(get_db)
) -> Settings:
    try:
        return settings_service.save_time_targets(db, admin, body)
    except SettingsError as exc:
        raise _fail(exc) from None


@router.put("/rating", response_model=Settings)
def save_rating(
    body: RatingBody, admin: Principal = Depends(get_current_principal), db: Session = Depends(get_db)
) -> Settings:
    try:
        return settings_service.save_rating(db, admin, body)
    except SettingsError as exc:
        raise _fail(exc) from None
