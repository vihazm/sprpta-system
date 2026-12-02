import json
import os

import httpx
import pymupdf
from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy import text as sql
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.db.session import get_db

router = APIRouter(
    prefix="/api/admin/policies",
    tags=["admin"],
    dependencies=[Depends(require_roles("admin"))],
)

MAX_PDF_BYTES = 5 * 1024 * 1024


@router.post("/preview-demo")
def preview_demo_pdf(file: UploadFile):
    """Preview clauses in a fictional demo PDF, one clause per page."""
    clauses = read_demo_clauses(file)
    return {
        "fictional": True,
        "status": "preview_ready" if clauses else "no_demo_clauses",
        "clauses": clauses,
    }


@router.post("/index-demo")
def index_demo_pdf(file: UploadFile, db: Session = Depends(get_db)):
    """Save both fictional clauses and leave them inactive."""
    clauses = read_demo_clauses(file, allow_ocr=False)
    if sorted(clause["clause_id"] for clause in clauses) != ["DEMO-01", "DEMO-02"]:
        raise HTTPException(422, "Choose a demo PDF with exactly one DEMO-01 and one DEMO-02.")
    try:
        response = httpx.post(
            "http://127.0.0.1:11434/api/embed",
            json={"model": "bge-m3", "input": [clause["text"] for clause in clauses]},
            timeout=60,
        )
        response.raise_for_status()
        embeddings = response.json()["embeddings"]
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as error:
        raise HTTPException(503, "Ollama embedding service unavailable.") from error
    if not isinstance(embeddings, list) or len(embeddings) != 2 or any(
        not isinstance(vector, list) or len(vector) != 1024 for vector in embeddings
    ):
        raise HTTPException(503, "Ollama returned invalid demo embeddings.")
    try:
        for clause, embedding in zip(clauses, embeddings, strict=True):
            db.execute(
                sql("""
                    INSERT INTO demo_policy_clauses
                        (clause_id, clause_text, page_number, embedding, active)
                    VALUES (:clause_id, :text, :page, CAST(:embedding AS vector), false)
                    ON CONFLICT (clause_id) DO UPDATE SET
                        clause_text = EXCLUDED.clause_text,
                        page_number = EXCLUDED.page_number,
                        embedding = EXCLUDED.embedding,
                        active = false
                    """),
                {**clause, "embedding": json.dumps(embedding)},
            )
        db.commit()
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(503, "Local demo database unavailable.") from error
    return {"fictional": True, "status": "indexed", "saved_count": 2}


@router.post("/activate-demo")
def activate_demo_pdf(db: Session = Depends(get_db)):
    """Activate the two already indexed fictional clauses."""
    try:
        result = db.execute(sql("""
            UPDATE demo_policy_clauses
            SET active = true
            WHERE clause_id IN ('DEMO-01', 'DEMO-02')
            """))
        if result.rowcount != 2:
            db.rollback()
            raise HTTPException(409, "Index both demo clauses before activating them.")
        db.commit()
    except SQLAlchemyError as error:
        db.rollback()
        raise HTTPException(503, "Local demo database unavailable.") from error
    return {"fictional": True, "status": "active", "activated_count": 2}


def read_demo_clauses(file: UploadFile, *, allow_ocr: bool = True) -> list[dict]:
    content = file.file.read(MAX_PDF_BYTES + 1)
    if len(content) > MAX_PDF_BYTES:
        raise HTTPException(413, "Demo PDFs can be up to 5 MiB.")
    if not content.startswith(b"%PDF-"):
        raise HTTPException(422, "Choose a PDF file.")

    clauses = []
    try:
        with pymupdf.open(stream=content, filetype="pdf") as document:
            if document.needs_pass or len(document) > 20:
                raise HTTPException(422, "Choose an unlocked PDF with up to 20 pages.")
            for page_number, page in enumerate(document, start=1):
                page_text = page.get_text()
                scanned_page = not page_text.strip() and bool(page.get_images())
                if scanned_page:
                    if not allow_ocr:
                        raise HTTPException(422, "Preview the scan and index a verified text PDF.")
                    tessdata = os.getenv("TESSDATA_PREFIX")
                    if not tessdata:
                        raise HTTPException(422, "Scanned PDFs require the local Sinhala OCR language files.")
                    try:
                        scanned_text = page.get_textpage_ocr(
                            language="sin+eng", dpi=300, full=True, tessdata=tessdata
                        )
                        page_text = page.get_text(textpage=scanned_text)
                    except (RuntimeError, ValueError) as error:
                        raise HTTPException(503, "The local Sinhala OCR service is unavailable.") from error
                for clause_id in ("DEMO-01", "DEMO-02"):
                    _, marker, text = page_text.partition(f"{clause_id}:")
                    if marker and text.strip():
                        clause = {"clause_id": clause_id, "page": page_number, "text": " ".join(text.split())}
                        if scanned_page:
                            clause["requires_review"] = True
                        clauses.append(clause)
    except pymupdf.FileDataError as error:
        raise HTTPException(422, "The PDF could not be opened.") from error

    return clauses
