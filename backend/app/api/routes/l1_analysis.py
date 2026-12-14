"""Reads complaint text, emails and images for the Level 1 officer: /api/l1/analysis.

These calls only read and suggest. They save nothing and decide nothing; the officer checks every value and
saves, forwards or rejects the complaint through /api/l1/complaints.
"""

from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import error, get_current_principal, require_roles
from app.db.session import get_db
from app.schemas.l1_analysis import Analysis, EmailAnalysis, ImageAnalysis, TextBody, VoiceAnalysis
from app.services import complaint_analysis_service as analysis
from app.services import audit_service, llm_extractor
from app.services import voice_transcription_service as voice
from app.services.auth_service import Principal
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
        "voice": voice.available(),
        "capabilities": {
            "text": "available",
            "email": "available",
            "image_ocr": "available" if ocr else "not_configured",
            "voice_transcription": "available" if voice.available() else "not_configured",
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


@router.post("/voice", response_model=VoiceAnalysis)
async def analyze_voice(
    file: UploadFile = File(),
    consent: Annotated[bool, Form()] = False,
    user: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> VoiceAnalysis:
    """A recording read into text and then analysed like typed text. The recording is not stored; nothing is saved here."""
    data = await _read(file, voice.MAX_AUDIO_BYTES)
    try:
        result = voice.transcribe(data, consent=consent)
    except ComplaintError as exc:
        raise _fail(exc) from None
    audit_service.record(
        db, user, action="voice.transcribe", entity_type="voice_transcription", entity_id=None,
        details={"bytes": len(data), "language": result.language, "seconds": round(result.duration or 0), "consent": True},
    )
    db.commit()
    try:
        read = analysis.analyze_text(db, result.text)
    except ComplaintError as exc:
        raise _fail(exc) from None
    return VoiceAnalysis(
        file_name=(file.filename or "recording")[:200], size=len(data), duration_seconds=result.duration,
        language=result.language, transcript=result.text, warnings=result.warnings, analysis=read,
    )


@router.post("/image", response_model=ImageAnalysis)
async def analyze_image(file: UploadFile = File(), db: Session = Depends(get_db)) -> ImageAnalysis:
    data = await _read(file, analysis.MAX_IMAGE_BYTES)
    try:
        return analysis.analyze_image(db, data, file.filename or "image")
    except ComplaintError as exc:
        raise _fail(exc) from None
