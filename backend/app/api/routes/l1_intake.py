"""The complaint reader: /api/l1/intake (office staff only).

It reads only what an officer hands it: no mailbox or messaging connection, and it never makes a complaint.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Path, Response, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import error, get_current_principal, require_roles
from app.core.config import settings
from app.db.session import get_db
from app.schemas.admin_users import MAX_ID
from app.schemas.l1_intake import Capabilities, IntakeOut, IntakeSummary, LinkIn, TextIn, TextOut
from app.services import intake_sources
from app.services import intake_service as intakes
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


@router.get("/capabilities", response_model=Capabilities)
def capabilities() -> Capabilities:
    return Capabilities(
        photo_languages=intake_sources.photo_languages(),
        model=settings.ai_intake_enabled,
    )


@router.get("", response_model=list[IntakeSummary])
def waiting(user: Principal = Depends(get_current_principal), db: Session = Depends(get_db)):
    return intakes.waiting(db, user)


@router.post("/text", response_model=IntakeOut, status_code=201)
def analyze_text(body: TextIn, user: Principal = Depends(get_current_principal), db: Session = Depends(get_db)):
    try:
        return intakes.analyze(db, user, body.source, body.text.encode())
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.post("/email", response_model=IntakeOut, status_code=201)
def analyze_email(
    file: UploadFile = File(), user: Principal = Depends(get_current_principal), db: Session = Depends(get_db)
):
    """An .eml file. A pasted email is sent as one too, so both have the same 10 MB limit."""
    content = file.file.read(intake_sources.MAX_EMAIL_BYTES + 1)
    try:
        if not content.strip():
            raise ComplaintError(422, "empty_email", "Choose an .eml file or paste the email.")
        if len(content) > intake_sources.MAX_EMAIL_BYTES:
            raise ComplaintError(413, "file_too_large", "An email can be at most 10 MB.")
        return intakes.analyze(db, user, "email", content)
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.post("/photo", response_model=TextOut)
def read_photo(file: UploadFile = File()) -> TextOut:
    """The text in a photo, for the officer to check before it is analysed. Nothing is saved."""
    try:
        return TextOut(text=intake_sources.read_photo(file.file.read(intake_sources.MAX_IMAGE_BYTES + 1)))
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.get("/{intake_id}", response_model=IntakeOut)
def get_intake(intake_id: IntakeId, user: Principal = Depends(get_current_principal), db: Session = Depends(get_db)):
    try:
        return intakes.get(db, user, intake_id)
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.post("/{intake_id}/reanalyze", response_model=IntakeOut)
def reanalyze(intake_id: IntakeId, user: Principal = Depends(get_current_principal), db: Session = Depends(get_db)):
    try:
        return intakes.reanalyze(db, user, intake_id)
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.post("/{intake_id}/link", status_code=204)
def link(
    intake_id: IntakeId,
    body: LinkIn,
    user: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> Response:
    try:
        intakes.link(db, user, intake_id, body.complaint_id)
    except ComplaintError as exc:
        raise _fail(exc) from None
    return Response(status_code=204)
