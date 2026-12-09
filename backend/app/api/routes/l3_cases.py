"""The Level 3 chairman's escalated cases: /api/l3/cases and /api/l3/dashboard (Level 3 only).

Opening a case, deciding it, the solution document, approving and the attachments are the Level 2 handlers: the
service finds the cases by the signed-in role, so Level 3 reaches only the cases escalated to it.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.api.routes import l2_cases
from app.db.session import get_db
from app.schemas.admin_users import NoNul
from app.schemas.l2_cases import CaseDetail, SeverityFilter
from app.schemas.l3_cases import L3CasePage, L3DashboardOut, L3View
from app.services import l3_case_service

router = APIRouter(
    prefix="/api/l3/cases",
    tags=["l3"],
    dependencies=[Depends(require_roles("l3")), Depends(l2_cases._no_store)],
)


@router.get("", response_model=L3CasePage)
def list_cases(
    view: L3View | None = None,
    severity: SeverityFilter | None = None,
    search: Annotated[str, NoNul, Query(max_length=100)] = "",
    page: int = Query(1, ge=1),
    db: Session = Depends(get_db),
) -> L3CasePage:
    return l3_case_service.list_cases(db, view=view, severity=severity, search=search, page=page)


router.add_api_route("/{complaint_id}", l2_cases.get_case, methods=["GET"], response_model=CaseDetail)
router.add_api_route("/{complaint_id}/decision", l2_cases.record_decision, methods=["PUT"], response_model=CaseDetail)
router.add_api_route(
    "/{complaint_id}/solution-document", l2_cases.create_solution_document, methods=["POST"],
    response_model=CaseDetail, status_code=201,
)
router.add_api_route("/{complaint_id}/solution-document", l2_cases.solution_document, methods=["GET"])
router.add_api_route("/{complaint_id}/approve", l2_cases.approve, methods=["POST"], response_model=CaseDetail)
router.add_api_route("/{complaint_id}/attachments/{attachment_id}", l2_cases.attachment, methods=["GET"])


dashboard_router = APIRouter(prefix="/api/l3/dashboard", tags=["l3"], dependencies=[Depends(require_roles("l3"))])


@dashboard_router.get("", response_model=L3DashboardOut)
def dashboard(response: Response, db: Session = Depends(get_db)) -> L3DashboardOut:
    response.headers["Cache-Control"] = "no-store"
    return l3_case_service.dashboard(db)
