"""The Level 2 area officer's cases: /api/l2/cases (area officers only, own area only)."""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path as PathParam, Query, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import error, get_current_principal, require_roles
from app.core.config import settings
from app.core.enums import ComplaintStatus
from app.db.session import get_db
from app.models import Complaint, ComplaintCategory
from app.schemas.admin_users import MAX_ID, NoNul
from app.schemas.l2_cases import (
    CaseDetail,
    CaseFilter,
    CasePage,
    CaseSort,
    DecisionBody,
    EscalateBody,
    SeverityFilter,
    SolutionDocumentBody,
)
from app.services import ai_adapter, audit_service, policy_rag
from app.services import l2_case_service as cases
from app.services.auth_service import Principal
from app.services.complaint_intake_service import ComplaintError


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/api/l2/cases",
    tags=["l2"],
    dependencies=[Depends(require_roles("l2")), Depends(_no_store)],
)


ComplaintId = Annotated[int, PathParam(ge=1, le=MAX_ID)]
SuggestionId = ComplaintId
OtherId = Annotated[int, PathParam(ge=1, le=MAX_ID)]


def _fail(exc: ComplaintError) -> HTTPException:
    return error(exc.status, exc.code, exc.message)


def _file(path: Path, name: str, media_type: str) -> FileResponse:
    if not path.is_file():
        raise error(404, "file_missing", "The file could not be found on the server.")
    return FileResponse(
        path,
        media_type=media_type,
        filename=name,
        content_disposition_type="inline",  # opens in the browser, where it can be printed or saved
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.get("", response_model=CasePage)
def list_cases(
    status: CaseFilter | None = None,
    severity: SeverityFilter | None = None,
    search: Annotated[str, NoNul, Query(max_length=100)] = "",
    sort: CaseSort = "urgent",
    page: int = Query(1, ge=1),
    officer: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> CasePage:
    try:
        return cases.list_cases(db, officer, status=status, severity=severity, search=search, sort=sort, page=page)
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.get("/{complaint_id}", response_model=CaseDetail)
def get_case(
    complaint_id: ComplaintId, officer: Principal = Depends(get_current_principal), db: Session = Depends(get_db)
) -> CaseDetail:
    try:
        return cases.get_case(db, officer, complaint_id)
    except ComplaintError as exc:
        raise _fail(exc) from None


def request_suggestion_demo(
    complaint_id: ComplaintId, officer: Principal = Depends(get_current_principal), db: Session = Depends(get_db)
) -> dict:
    try:
        complaint = cases.get_case(db, officer, complaint_id)
    except ComplaintError as exc:
        raise _fail(exc) from None
    return build_suggestion(db, officer, complaint_id, complaint.description, complaint.category)


def build_suggestion(
    db: Session, officer: Principal, complaint_id: int, description: str | None, category: str | None
) -> dict:
    if not description or not description.strip():
        raise error(422, "description_required", "This case has no description to base a suggestion on.")
    try:
        result = policy_rag.request_suggestion(db, officer.id, complaint_id, description, category)
    except policy_rag.SuggestionRateLimited as exc:
        db.rollback()
        raise error(429, "too_many_requests", "Too many suggestions requested. Wait a minute and try again.") from exc
    except ai_adapter.AiTimeout as exc:
        db.rollback()
        record_suggestion(db, officer, complaint_id, "timeout")
        raise error(504, "ai_timeout", "The suggestion took too long. Continue the review manually.") from exc
    except (ai_adapter.AiUnavailable, SQLAlchemyError) as exc:
        db.rollback()
        record_suggestion(db, officer, complaint_id, "unavailable")
        raise error(503, "ai_unavailable", "AI suggestions are unavailable. Continue the review manually.") from exc
    record_suggestion(db, officer, complaint_id, result["status"])
    return result


def record_suggestion(db: Session, officer: Principal, complaint_id: int, status: str) -> None:
    try:
        audit_service.record(
            db, officer, action="complaint.ai_suggestion", entity_type="complaint",
            entity_id=complaint_id, complaint_id=complaint_id, details={"status": status},
        )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise error(503, "ai_unavailable", "AI suggestions are unavailable. Continue the review manually.") from exc


class FollowedBody(BaseModel):
    followed: bool


def record_followed(
    db: Session, officer: Principal, complaint_id: int, suggestion_id: int, body: FollowedBody
) -> dict:
    try:
        if not policy_rag.mark_followed(db, officer.id, complaint_id, suggestion_id, body.followed):
            raise error(404, "not_found", "Suggestion not found.")
        audit_service.record(
            db, officer, action="complaint.ai_suggestion_followed", entity_type="complaint",
            entity_id=complaint_id, complaint_id=complaint_id,
            details={"suggestion_id": suggestion_id, "followed": body.followed},
        )
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise error(503, "ai_unavailable", "The answer could not be saved. Try again.") from exc
    return {"followed": body.followed}


def mark_suggestion_followed(
    complaint_id: ComplaintId, suggestion_id: SuggestionId, body: FollowedBody,
    officer: Principal = Depends(get_current_principal), db: Session = Depends(get_db),
) -> dict:
    return record_followed(db, officer, complaint_id, suggestion_id, body)


def cited_policy(
    complaint_id: ComplaintId, suggestion_id: SuggestionId, version_id: OtherId,
    officer: Principal = Depends(get_current_principal), db: Session = Depends(get_db),
) -> Response:
    found = policy_rag.cited_policy_pdf(db, officer.id, complaint_id, suggestion_id, version_id)
    if found is None:
        raise error(404, "not_found", "This suggestion did not cite that policy.")
    filename, content = found
    safe_name = "".join(ch for ch in filename if ch.isalnum() or ch in "._- ") or "policy.pdf"
    return Response(content, media_type="application/pdf", headers={
        # inline: opens in the browser's PDF viewer, which can jump to the cited page (#page=N)
        "Content-Disposition": f'inline; filename="{safe_name}"',
        "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
    })


CITED_POLICY = "/{complaint_id}/suggestion-demo/{suggestion_id}/policies/{version_id}"
if settings.is_development:
    router.add_api_route("/{complaint_id}/suggestion-demo", request_suggestion_demo, methods=["POST"])
    router.add_api_route(
        "/{complaint_id}/suggestion-demo/{suggestion_id}/followed", mark_suggestion_followed, methods=["PUT"]
    )
    router.add_api_route(CITED_POLICY, cited_policy, methods=["GET"])


@router.post("/{complaint_id}/review", response_model=CaseDetail)
def start_review(
    complaint_id: ComplaintId, officer: Principal = Depends(get_current_principal), db: Session = Depends(get_db)
) -> CaseDetail:
    """Called when the officer opens a case: a Forwarded case becomes Under review."""
    try:
        return cases.start_review(db, officer, complaint_id)
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.put("/{complaint_id}/decision", response_model=CaseDetail)
def record_decision(
    complaint_id: ComplaintId,
    body: DecisionBody,
    officer: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> CaseDetail:
    try:
        return cases.record_decision(db, officer, complaint_id, body)
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.post("/{complaint_id}/solution-document", response_model=CaseDetail, status_code=201)
def create_solution_document(
    complaint_id: ComplaintId,
    body: SolutionDocumentBody,
    officer: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> CaseDetail:
    try:
        return cases.create_solution_document(db, officer, complaint_id, body)
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.get("/{complaint_id}/solution-document")
def solution_document(
    complaint_id: ComplaintId, officer: Principal = Depends(get_current_principal), db: Session = Depends(get_db)
) -> FileResponse:
    try:
        path, name = cases.solution_document_file(db, officer, complaint_id)
    except ComplaintError as exc:
        raise _fail(exc) from None
    return _file(path, name, "application/pdf")


@router.post("/{complaint_id}/approve", response_model=CaseDetail)
def approve(
    complaint_id: ComplaintId,
    officer: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> CaseDetail:
    try:
        return cases.approve(db, officer, complaint_id)
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.post("/{complaint_id}/escalate", response_model=CaseDetail)
def escalate(
    complaint_id: ComplaintId,
    body: EscalateBody,
    officer: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> CaseDetail:
    try:
        return cases.escalate(db, officer, complaint_id, body)
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.get("/{complaint_id}/attachments/{attachment_id}")
def attachment(
    complaint_id: ComplaintId,
    attachment_id: OtherId,
    officer: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> FileResponse:
    try:
        path, name, media_type = cases.attachment_file(db, officer, complaint_id, attachment_id)
    except ComplaintError as exc:
        raise _fail(exc) from None
    return _file(path, name, media_type)


l3_suggestion_router = APIRouter(
    prefix="/api/l3/cases",
    tags=["l3"],
    dependencies=[Depends(require_roles("l3")), Depends(_no_store)],
)


@l3_suggestion_router.post("/{complaint_id}/suggestion-demo")
def request_escalated_suggestion_demo(
    complaint_id: ComplaintId, officer: Principal = Depends(get_current_principal), db: Session = Depends(get_db)
) -> dict:
    complaint = db.scalar(
        select(Complaint).where(Complaint.id == complaint_id, Complaint.status == ComplaintStatus.ESCALATED)
    )
    if complaint is None:
        raise error(404, "not_found", "Escalated case not found.")
    category = db.scalar(select(ComplaintCategory.name).where(ComplaintCategory.id == complaint.category_id))
    return build_suggestion(db, officer, complaint_id, complaint.description, category)


l3_suggestion_router.add_api_route(
    "/{complaint_id}/suggestion-demo/{suggestion_id}/followed", mark_suggestion_followed, methods=["PUT"]
)
l3_suggestion_router.add_api_route(CITED_POLICY, cited_policy, methods=["GET"])
