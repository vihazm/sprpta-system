"""The audit trail viewer: /api/l3/audit (Level 3 only, read-only: there is a GET and nothing else)."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import error, require_roles
from app.api.routes import l2_cases
from app.db.session import get_db
from app.schemas.admin_users import MAX_ID, NoNul
from app.schemas.l3_audit import AuditPage
from app.services import l3_audit_service

router = APIRouter(
    prefix="/api/l3/audit",
    tags=["l3"],
    dependencies=[Depends(require_roles("l3")), Depends(l2_cases._no_store)],
)


@router.get("", response_model=AuditPage)
def audit_trail(
    user_id: int | None = Query(None, ge=1, le=MAX_ID),
    case: Annotated[str, NoNul, Query(max_length=40)] = "",
    action: Annotated[str | None, NoNul, Query(max_length=80)] = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = Query(1, ge=1),
    db: Session = Depends(get_db),
) -> AuditPage:
    if date_from and date_to and date_from > date_to:
        raise error(422, "bad_period", "The start date must be on or before the end date.")
    return l3_audit_service.list_entries(
        db, user_id=user_id, case=case, action=action, date_from=date_from, date_to=date_to, page=page
    )
