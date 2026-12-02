"""Admin workflow for versioned fictional AI1 documents in a local database."""
import json
import os
from typing import Annotated

import httpx
import pymupdf
from fastapi import APIRouter, Depends, Form, Response, UploadFile
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import error, require_roles
from app.db.session import get_db
from app.services.local_policy_reader import split_clauses

router = APIRouter(
    prefix="/api/admin/local-policy-versions",
    tags=["admin-ai1-local"],
    dependencies=[Depends(require_roles("admin"))],
)
Database = Annotated[Session, Depends(get_db)]
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class ReviewedClause(BaseModel):
    ref: Label
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=6000)]


class Review(BaseModel):
    clauses: list[ReviewedClause] = Field(min_length=1, max_length=200)


class RetrievalQuery(BaseModel):
    complaint: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


def load_version(db: Session, version_id: int, *, lock: bool = False):
    sql = "SELECT * FROM rag_local_versions WHERE id = :id"
    if lock:
        sql += " FOR UPDATE"
    row = db.execute(text(sql), {"id": version_id}).mappings().one_or_none()
    if row is None:
        raise error(404, "version_missing", "Policy version not found.")
    return row


def embed(texts: list[str]) -> list[list[float]]:
    try:
        response = httpx.post(
            "http://127.0.0.1:11434/api/embed",
            json={"model": "bge-m3", "input": texts},
            timeout=60,
        ).raise_for_status()
        vectors = response.json()["embeddings"]
        if len(vectors) != len(texts) or any(len(vector) != 1024 for vector in vectors):
            raise ValueError("Unexpected embedding dimensions")
    except (httpx.HTTPError, ValueError, TypeError, KeyError) as exc:
        raise error(503, "embedding_unavailable", "Local embedding service unavailable.") from exc
    return vectors


@router.post("", status_code=201)
def upload_draft(file: UploadFile, document_key: Annotated[Label, Form()], version_label: Annotated[Label, Form()], db: Database):
    limit = 5 * 1024 * 1024
    content = file.file.read(limit + 1)
    if len(content) > limit:
        raise error(413, "pdf_too_large", "Choose a PDF no larger than 5 MiB.")
    if not content.startswith(b"%PDF-"):
        raise error(422, "invalid_pdf", "Choose a PDF file.")
    pages = []
    used_ocr = False
    try:
        with pymupdf.open(stream=content, filetype="pdf") as document:
            if document.needs_pass or not 1 <= len(document) <= 20:
                raise error(422, "invalid_pdf", "Choose an unlocked PDF with one to twenty pages.")
            for page in document:
                extracted = page.get_text()
                if not extracted.strip() and page.get_images():
                    tessdata = os.getenv("TESSDATA_PREFIX")
                    if not tessdata:
                        raise error(503, "ocr_unavailable", "Configure the local Sinhala OCR language files.")
                    if page.rect.width * page.rect.height > 1_000_000:
                        raise error(422, "page_too_large", "Scan page is too large for local OCR.")
                    extracted = page.get_text(textpage=page.get_textpage_ocr(
                        language="sin+eng", dpi=300, full=True, tessdata=tessdata
                    ))
                    used_ocr = True
                pages.append(extracted)
    except (pymupdf.FileDataError, RuntimeError, ValueError) as exc:
        raise error(422, "pdf_read_failed", "The PDF text could not be read.") from exc
    try:
        version_id = db.execute(text("""
            INSERT INTO rag_local_versions (document_key, version_label, filename, pdf_bytes, page_count)
            VALUES (:key, :label, :name, :pdf, :pages) RETURNING id
            """), {"key": document_key, "label": version_label, "name": file.filename or "policy.pdf",
                   "pdf": content, "pages": len(pages)}).scalar_one()
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise error(409, "duplicate_version", "That document version already exists.") from exc
    return {"version_id": version_id, "status": "draft", "ocr_applied": used_ocr,
            "pages": pages, "suggested_clauses": split_clauses(pages)}


@router.get("/{version_id}/source")
def original_pdf(version_id: int, db: Database):
    version = load_version(db, version_id)
    return Response(bytes(version["pdf_bytes"]), media_type="application/pdf", headers={
        "Content-Disposition": "attachment; filename=policy.pdf", "Cache-Control": "no-store",
    })


@router.put("/{version_id}/review")
def review_draft(version_id: int, body: Review, db: Database):
    version = load_version(db, version_id, lock=True)
    if version["status"] != "draft":
        raise error(409, "not_draft", "Only draft versions can be edited.")
    if any(not clause.page_start <= clause.page_end <= version["page_count"] for clause in body.clauses):
        raise error(422, "invalid_page_range", "Clause pages must be within the original PDF.")
    db.execute(text("UPDATE rag_local_versions SET reviewed_clauses = CAST(:clauses AS jsonb) WHERE id = :id"),
               {"id": version_id, "clauses": json.dumps([clause.model_dump() for clause in body.clauses])})
    db.commit()
    return {"status": "reviewed", "clause_count": len(body.clauses)}


@router.post("/{version_id}/index")
def index_reviewed_version(version_id: int, db: Database):
    version = load_version(db, version_id, lock=True)
    clauses = version["reviewed_clauses"]
    if version["status"] != "draft" or not clauses:
        raise error(409, "review_required", "Review a draft before indexing.")
    for position, (clause, vector) in enumerate(zip(clauses, embed([c["text"] for c in clauses]), strict=True), 1):
        db.execute(text("""
            INSERT INTO rag_local_clauses (version_id, position, ref, page_start, page_end, clause_text, embedding)
            VALUES (:id, :position, :ref, :page_start, :page_end, :text, CAST(:embedding AS vector))
            """), {**clause, "id": version_id, "position": position, "embedding": json.dumps(vector)})
    db.execute(text("UPDATE rag_local_versions SET status = 'indexed' WHERE id = :id"), {"id": version_id})
    db.commit()
    return {"status": "indexed", "clause_count": len(clauses)}


@router.post("/{version_id}/activate")
def activate_version(version_id: int, db: Database, approval_confirmed: bool = False):
    if not approval_confirmed:
        raise error(422, "approval_required", "Confirm policy approval before activation.")
    document_key = load_version(db, version_id)["document_key"]
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": document_key})
    version = load_version(db, version_id, lock=True)
    if version["status"] not in ("indexed", "active"):
        raise error(409, "not_indexed", "Index the reviewed version before activation.")
    db.execute(text("""
        UPDATE rag_local_versions SET status = 'retired'
        WHERE document_key = :key AND status = 'active' AND id <> :id
        """), {"key": document_key, "id": version_id})
    db.execute(text("UPDATE rag_local_versions SET status = 'active', approved = true WHERE id = :id"), {"id": version_id})
    db.commit()
    return {"status": "active", "version_id": version_id}


@router.post("/retrieval-demo")
def retrieve_active_clauses(body: RetrievalQuery, db: Database):
    vector, = embed([body.complaint])
    rows = db.execute(text("""
        SELECT v.id AS version_id, v.document_key, v.version_label, v.filename,
               c.ref, c.page_start, c.page_end, c.clause_text
        FROM rag_local_clauses c JOIN rag_local_versions v ON v.id = c.version_id
        WHERE v.status = 'active' AND v.approved
          AND 1 - (c.embedding <=> CAST(:query AS vector)) >= 0.65
        ORDER BY c.embedding <=> CAST(:query AS vector), v.id, c.position
        LIMIT 5
        """), {"query": json.dumps(vector)}).mappings().all()
    return {"clauses": [dict(row) for row in rows]}
