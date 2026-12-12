"""Reads complaint text, emails and images for the Level 1 officer: /api/l1/analysis.

These calls only read and suggest. They save nothing and decide nothing; the officer checks every value and
saves, forwards or rejects the complaint through /api/l1/complaints.
"""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import error, require_roles
from app.db.session import get_db
from app.schemas.l1_analysis import Analysis, EmailAnalysis, ImageAnalysis, TextBody
from app.services import complaint_analysis_service as analysis
from app.services import llm_extractor
from app.services.complaint_intake_service import ComplaintError


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/api/l1/analysis",
    tags=["l1"],
    dependencies=[Depends(require_roles("l1")), Depends(_no_store)],
)


def _fail(exc: ComplaintError) -> HTTPException:
    return error(exc.status, exc.code, exc.message)


async def _read(file: UploadFile, limit: int) -> bytes:
    data = await file.read(limit + 1)
    await file.close()
    return data


@router.get("/status")
def engine_status() -> dict:
    """What this server can really do right now, so the screen never offers something that cannot work.

    The old flat flags (text, email, image) stay for the current screens; `capabilities` says more: available,
    disabled (switched off), unavailable (on but not answering) or not_configured (never set up). No addresses
    or settings are returned.
    """
    ocr = analysis.ocr_available()
    artifacts = Path(__file__).resolve().parents[3] / "ml" / "artifacts"
    classifier = "available" if artifacts.is_dir() and any(artifacts.glob("*.joblib")) else "not_configured"
    return {
        "engine": analysis.ENGINE,
        "text": True,
        "email": True,
        "image": ocr,
        "capabilities": {
            "text": "available",
            "email": "available",
            "image_ocr": "available" if ocr else "not_configured",
            "llm_extraction": llm_extractor.availability(),
            "ml_classifier": classifier,
            "semantic_duplicates": "not_configured",  # needs the pgvector extension and an embedding model
        },
    }


@router.post("/text", response_model=Analysis)
def analyze_text(body: TextBody, db: Session = Depends(get_db)) -> Analysis:
    try:
        return analysis.analyze_text(db, body.text)
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.post("/email", response_model=EmailAnalysis)
async def analyze_email(
    file: Annotated[UploadFile | None, File()] = None,
    raw: Annotated[str | None, Form(max_length=analysis.MAX_EMAIL_BYTES)] = None,
    db: Session = Depends(get_db),
) -> EmailAnalysis:
    """An uploaded .eml file, or the pasted source of a message."""
    if file is not None:
        data = await _read(file, analysis.MAX_EMAIL_BYTES)
    elif raw:
        data = raw.encode("utf-8")
    else:
        raise error(422, "empty_email", "Upload an .eml file or paste the email.")
    try:
        return analysis.analyze_email(db, data)
    except ComplaintError as exc:
        raise _fail(exc) from None


@router.post("/image", response_model=ImageAnalysis)
async def analyze_image(file: UploadFile = File(), db: Session = Depends(get_db)) -> ImageAnalysis:
    data = await _read(file, analysis.MAX_IMAGE_BYTES)
    try:
        return analysis.analyze_image(db, data, file.filename or "image")
    except ComplaintError as exc:
        raise _fail(exc) from None
