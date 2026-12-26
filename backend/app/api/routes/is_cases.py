"""The implementing (ground-level) staff portal: /api/is/cases (implementing staff only)."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Path as PathParam, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import error, require_roles
from app.core.enums import DecisionAction
from app.db.session import get_db
from app.schemas.admin_users import MAX_ID, NoNul
from app.schemas.is_cases import (
    HandledFilter,
    HandledPage,
    HandledPeriod,
    HandledSort,
    IsCase,
    MarkDoneBody,
    ProofFile,
)
from app.services import is_case_service as service
from app.services import is_handled_service
from app.services.auth_service import Principal
from app.services.complaint_intake_service import ComplaintError


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/api/is/cases", tags=["is"], dependencies=[Depends(_no_store)])

CaseId = Annotated[int, PathParam(ge=1, le=MAX_ID)]
FileId = Annotated[int, PathParam(ge=1, le=MAX_ID)]
Staff = Annotated[Principal, Depends(require_roles("implementing_staff"))]


def _fail(exc: ComplaintError) -> HTTPException:
    return error(exc.status, exc.code, exc.message)


@router.get("/search", response_model=IsCase)
def search(staff: Staff, q: Annotated[str, NoNul, Query(min_length=1, max_length=40)], db: Session = Depends(get_db)):
    """Find a case by its ID: "123", "000123" and "SPRPTA-2026-000123" all work."""
    try:
        return service.search(db, staff, q)
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.get("/handled", response_model=HandledPage)
def handled(
    staff: Staff,
    show: HandledFilter | None = None,
    action: DecisionAction | None = None,
    period: HandledPeriod = "all",
    search: Annotated[str, NoNul, Query(max_length=100)] = "",
    sort: HandledSort = "newest",
    page: Annotated[int, Query(ge=1, le=1_000_000)] = 1,
    db: Session = Depends(get_db),
) -> HandledPage:
    """The cases the signed-in staff member marked done."""
    return is_handled_service.list_handled(
        db, staff, show=show, action=action, period=period, search=search, sort=sort, page=page
    )


@router.get("/handled/summary")
def work_summary(
    staff: Staff, month: Annotated[str, Query(pattern=r"^20\d{2}-(0[1-9]|1[0-2])$")], db: Session = Depends(get_db)
) -> Response:
    """One month of the signed-in staff member's work as a PDF, for example ?month=2026-12."""
    try:
        content = is_handled_service.summary_pdf(db, staff, month)
    except ComplaintError as exc:
        raise _fail(exc) from None
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="sprpta-work-summary-{month}.pdf"', "Cache-Control": "no-store"},
    )


@router.get("/{case_id}", response_model=IsCase)
def one_case(case_id: CaseId, staff: Staff, db: Session = Depends(get_db)) -> IsCase:
    try:
        return service.get(db, staff, case_id)
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.get("/{case_id}/solution-document")
def solution_document(case_id: CaseId, staff: Staff, db: Session = Depends(get_db)) -> FileResponse:
    try:
        path, name = service.solution_document(db, staff, case_id)
    except ComplaintError as exc:
        raise _fail(exc) from None
    if not path.is_file():
        raise error(404, "file_missing", "The file could not be found on the server.")
    return FileResponse(
        path,
        media_type="application/pdf",
        filename=name,
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )


@router.post("/{case_id}/done", response_model=IsCase)
def mark_done(case_id: CaseId, body: MarkDoneBody, staff: Staff, db: Session = Depends(get_db)) -> IsCase:
    try:
        return service.mark_done(db, staff, case_id, body)
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.post("/{case_id}/proof", response_model=ProofFile, status_code=status.HTTP_201_CREATED)
def add_proof(case_id: CaseId, staff: Staff, file: UploadFile = File(), db: Session = Depends(get_db)) -> ProofFile:
    try:
        return service.add_proof(
            db,
            staff,
            case_id,
            file=file.file,
            file_name=file.filename or "file",
            mime_type=(file.content_type or "").split(";")[0].strip().lower(),
        )
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.get("/{case_id}/proof/{file_id}")
def view_proof(case_id: CaseId, file_id: FileId, staff: Staff, db: Session = Depends(get_db)):
    try:
        path, name, media_type = service.open_proof(db, staff, case_id, file_id)
    except ComplaintError as exc:
        raise _fail(exc) from None
    if not path.is_file():
        raise error(404, "file_missing", "The file could not be found on the server.")
    return FileResponse(
        path,
        media_type=media_type,
        filename=name,
        content_disposition_type="inline",
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
    )
