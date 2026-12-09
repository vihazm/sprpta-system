"""The Level 2 workload and deadline board: /api/l2/workload (area officers only, own area only)."""

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.api.deps import error, get_current_principal, require_roles
from app.db.session import get_db
from app.schemas.l2_cases import SeverityFilter, WorkloadOut
from app.services import l2_workload_service
from app.services.auth_service import Principal
from app.services.complaint_intake_service import ComplaintError

router = APIRouter(prefix="/api/l2/workload", tags=["l2"], dependencies=[Depends(require_roles("l2"))])


@router.get("", response_model=WorkloadOut)
def workload(
    response: Response,
    severity: SeverityFilter | None = None,
    officer: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> WorkloadOut:
    response.headers["Cache-Control"] = "no-store"
    try:
        return l2_workload_service.workload(db, officer, severity=severity)
    except ComplaintError as exc:
        raise error(exc.status, exc.code, exc.message) from None
