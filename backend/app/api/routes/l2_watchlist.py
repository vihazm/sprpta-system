"""The Level 2 repeat-offender watchlist: /api/l2/watchlist (area officers only, own area only)."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import error, get_current_principal, require_roles
from app.api.routes import l2_cases
from app.api.routes.l2_cases import ComplaintId
from app.db.session import get_db
from app.schemas.l2_watchlist import WatchlistCases, WatchlistKind, WatchlistOut
from app.services import l2_watchlist_service
from app.services.auth_service import Principal
from app.services.complaint_intake_service import ComplaintError

router = APIRouter(
    prefix="/api/l2/watchlist",
    tags=["l2"],
    dependencies=[Depends(require_roles("l2")), Depends(l2_cases._no_store)],
)


@router.get("", response_model=WatchlistOut)
def watchlist(
    kind: WatchlistKind = "vehicles", officer: Principal = Depends(get_current_principal), db: Session = Depends(get_db)
) -> WatchlistOut:
    try:
        return l2_watchlist_service.watchlist(db, officer, kind)
    except ComplaintError as exc:
        raise error(exc.status, exc.code, exc.message) from None


@router.get("/owners/{owner_id}", response_model=WatchlistCases)
def owner_cases(
    owner_id: ComplaintId, officer: Principal = Depends(get_current_principal), db: Session = Depends(get_db)
) -> WatchlistCases:
    try:
        return l2_watchlist_service.cases_behind(db, officer, "owners", owner_id)
    except ComplaintError as exc:
        raise error(exc.status, exc.code, exc.message) from None


@router.get("/{vehicle_id}", response_model=WatchlistCases)
def vehicle_cases(
    vehicle_id: ComplaintId, officer: Principal = Depends(get_current_principal), db: Session = Depends(get_db)
) -> WatchlistCases:
    try:
        return l2_watchlist_service.cases_behind(db, officer, "vehicles", vehicle_id)
    except ComplaintError as exc:
        raise error(exc.status, exc.code, exc.message) from None
