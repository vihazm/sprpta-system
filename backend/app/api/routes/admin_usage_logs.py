"""Usage logs: /api/admin/usage-logs (admin only)."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db
from app.schemas.admin_users import NoNul
from app.schemas.usage_logs import UsageEvent, UsagePage, UsageRole
from app.services import usage_log_service

router = APIRouter(prefix="/api/admin/usage-logs", tags=["admin"], dependencies=[Depends(require_roles("admin"))])


@router.get("", response_model=UsagePage)
def list_usage(
    response: Response,
    search: Annotated[str, NoNul, Query(max_length=100)] = "",
    role: UsageRole | None = None,
    event: UsageEvent | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(1, ge=1, le=10_000),
    db: Session = Depends(get_db),
) -> UsagePage:
    response.headers["Cache-Control"] = "no-store"
    return usage_log_service.list_usage(
        db, search=search.strip(), role=role, event=event, date_from=date_from, date_to=date_to, page=page
    )
