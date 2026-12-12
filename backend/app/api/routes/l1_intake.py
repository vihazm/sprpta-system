"""The Level 1 AI intake: /api/l1/intake. Reads a complaint source, keeps it, and returns a suggestion for the officer.

Nothing here registers, rejects or forwards a complaint; that stays with the officer in /api/l1/complaints.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Path, Query, Response, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import error, get_current_principal, require_roles
from app.db.session import get_db
from app.schemas.admin_users import MAX_ID
from app.schemas.l1_intake import FeedbackBody, IntakeOut, LinkBody, TextIntake
from app.services import complaint_analysis_service as reader
from app.services import intake_service
from app.services.auth_service import Principal
from app.services.complaint_intake_service import ComplaintError


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/api/l1/intake",
    tags=["l1"],
    dependencies=[Depends(require_roles("l1")), Depends(_no_store)],
)

IntakeId = Annotated[int, Path(ge=1, le=MAX_ID)]


def _fail(exc: ComplaintError) -> HTTPException:
    return error(exc.status, exc.code, exc.message)


@router.post("/text", response_model=IntakeOut, status_code=201)
def intake_text(body: TextIntake, user: Principal = Depends(get_current_principal), db: Session = Depends(get_db)) -> IntakeOut:
    try:
        return intake_service.create_text(db, user, body.text, body.medium_id)
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.post("/email", response_model=IntakeOut, status_code=201)
async def intake_email(
    file: Annotated[UploadFile | None, File()] = None,
    raw: Annotated[str | None, Form(max_length=reader.MAX_EMAIL_BYTES)] = None,
    medium_id: Annotated[int | None, Form(ge=1, le=MAX_ID)] = None,
    user: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> IntakeOut:
    if file is not None:
        data = await file.read(reader.MAX_EMAIL_BYTES + 1)
        await file.close()
    elif raw:
        data = raw.encode("utf-8")
    else:
        raise error(422, "empty_email", "Upload an .eml file or paste the email.")
    try:
        return intake_service.create_email(db, user, data, medium_id)
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.get("", response_model=list[IntakeOut])
def intakes_of_complaint(
    complaint_id: Annotated[int, Query(ge=1, le=MAX_ID)],
    user: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> list[IntakeOut]:
    """The officer's own stored intakes for one complaint, so a resumed draft gets its original source back."""
    return intake_service.for_complaint(db, user, complaint_id)


@router.post("/{intake_id}/link", response_model=IntakeOut)
def link_intake(
    intake_id: IntakeId, body: LinkBody, user: Principal = Depends(get_current_principal), db: Session = Depends(get_db)
) -> IntakeOut:
    try:
        return intake_service.link_to_complaint(db, user, intake_id, body.complaint_id)
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.get("/{intake_id}", response_model=IntakeOut)
def read_intake(intake_id: IntakeId, user: Principal = Depends(get_current_principal), db: Session = Depends(get_db)) -> IntakeOut:
    try:
        return intake_service.get(db, user, intake_id)
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.post("/{intake_id}/reanalyze", response_model=IntakeOut)
def reanalyze(intake_id: IntakeId, user: Principal = Depends(get_current_principal), db: Session = Depends(get_db)) -> IntakeOut:
    try:
        return intake_service.reanalyze(db, user, intake_id)
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.post("/{intake_id}/feedback", response_model=IntakeOut)
def feedback(
    intake_id: IntakeId, body: FeedbackBody, user: Principal = Depends(get_current_principal), db: Session = Depends(get_db)
) -> IntakeOut:
    try:
        return intake_service.add_feedback(db, user, intake_id, body)
    except ComplaintError as exc:
        raise _fail(exc) from None
