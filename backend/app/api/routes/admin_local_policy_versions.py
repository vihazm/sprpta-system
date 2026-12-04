"""Admin workflow for versioned policy documents in a local database (development only).

The two tables come from app/scripts/setup_ai1_local.sql, not the migrations, so every request first checks that they
exist and explains how to set them up if not. Every change is written to the audit trail.
"""
import json
import re
import time
from typing import Annotated

import pymupdf
from fastapi import APIRouter, Depends, Form, Path, Response, UploadFile
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import error, require_roles
from app.core.config import settings
from app.schemas.admin_users import MAX_ID
from app.db.session import get_db
from app.services import ai_adapter, audit_service, policy_rag
from app.services.auth_service import Principal
from app.services.local_policy_reader import split_clauses

SETUP_HELP = (
    "The policy tables are not set up in this database. Run backend/app/scripts/setup_ai1_local.sql "
    "(see the README section Local policy documents)."
)


def tables_ready(db: Session = Depends(get_db)) -> None:
    """Refuse with a clear message when the setup script has not been run on this database."""
    missing = db.execute(text(
        "SELECT to_regclass('rag_local_versions') IS NULL OR to_regclass('rag_local_clauses') IS NULL"
    )).scalar_one()
    if missing:
        raise error(409, "ai_tables_missing", SETUP_HELP)


Admin = Annotated[Principal, Depends(require_roles("admin"))]
router = APIRouter(
    prefix="/api/admin/local-policy-versions",
    tags=["admin-ai1-local"],
    dependencies=[Depends(require_roles("admin")), Depends(tables_ready)],
)
Database = Annotated[Session, Depends(get_db)]
VersionId = Annotated[int, Path(ge=1, le=MAX_ID)]


def _audit(db: Session, admin: Principal, action: str, version_id: int, **details) -> None:
    audit_service.record(
        db, admin, action=f"policy_version.{action}", entity_type="rag_local_versions", entity_id=version_id,
        details=details or None,
    )
Label = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
MAX_PAGES = 35
MAX_PDF_MIB = 10
MAX_CLAUSES = 400
FEE_AMOUNT = re.compile(r"(?<![\w.,])(?:\d{1,3}(?:,\d{3})+|\d{3,6})\.\d{2}(?!\d)")  # "1000.00", "1,000.00"
FEE_ROW_WORDING = re.compile(  # what every row of the offence fee tables repeats
    r"Administrative Service Fee which may be (?:get )?levied at the breach of the"
    r"|above offence for the (?:first|second|third|fourth|\S{1,3}\s?rst) time"
    r"|(?<![\w.])(?:i{1,3}|iv)\.(?=\s)",
    re.IGNORECASE,
)


def embedding_text(document_key: str, clause_text: str) -> str:
    """The text that is embedded for a clause. The document name in front tells apart rules that read alike in different
    documents (a bus rule and a three-wheeler rule), which raised the right-first rate from 9 to 19 of 32 complaints.

    The fee amounts of a fee table row and the wording that every row repeats are left out: they say nothing about what the
    rule is about, and with them a long offence row ranked below shorter clauses. The stored clause keeps them."""
    meaning = FEE_AMOUNT.sub(" ", FEE_ROW_WORDING.sub(" ", clause_text))
    return f"{document_key}: {' '.join(meaning.split())}"


class Rename(BaseModel):
    document_key: Label
    version_label: Label


class ReviewedClause(BaseModel):
    ref: Label
    page_start: int = Field(ge=1)
    page_end: int = Field(ge=1)
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=6000)]


class Review(BaseModel):
    clauses: list[ReviewedClause] = Field(min_length=1, max_length=MAX_CLAUSES)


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


@router.post("", status_code=201)
def upload_draft(
    file: UploadFile,
    document_key: Annotated[Label, Form()],
    version_label: Annotated[Label, Form()],
    db: Database,
    admin: Admin,
):
    limit = MAX_PDF_MIB * 1024 * 1024
    content = file.file.read(limit + 1)
    if len(content) > limit:
        raise error(413, "pdf_too_large", f"Choose a PDF no larger than {MAX_PDF_MIB} MiB.")
    if not content.startswith(b"%PDF-"):
        raise error(422, "invalid_pdf", "Choose a PDF file.")
    pages = []
    used_ocr = False
    try:
        with pymupdf.open(stream=content, filetype="pdf") as document:
            if document.needs_pass or not 1 <= len(document) <= MAX_PAGES:
                raise error(422, "invalid_pdf", f"Choose an unlocked PDF with one to {MAX_PAGES} pages.")
            for page in document:
                extracted = page.get_text()
                if not extracted.strip() and page.get_images():
                    tessdata = settings.tessdata_prefix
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
        _audit(db, admin, "upload", version_id, document_key=document_key, version_label=version_label,
               filename=file.filename or "policy.pdf", pages=len(pages), ocr_applied=used_ocr)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise error(409, "duplicate_version", "That document version already exists.") from exc
    return {"version_id": version_id, "status": "draft", "ocr_applied": used_ocr,
            "pages": pages, "suggested_clauses": split_clauses(pages)}


@router.get("")
def list_versions(db: Database):
    rows = db.execute(text("""
        SELECT v.id, v.document_key, v.version_label, v.filename, v.page_count, v.status, v.index_error,
               (SELECT count(*) FROM rag_local_clauses c WHERE c.version_id = v.id) AS clause_count
        FROM rag_local_versions v ORDER BY v.document_key, v.id DESC
        """)).mappings().all()
    return {"versions": [dict(row) for row in rows]}


@router.get("/{version_id}/source")
def original_pdf(version_id: VersionId, db: Database):
    version = load_version(db, version_id)
    return Response(bytes(version["pdf_bytes"]), media_type="application/pdf", headers={
        "Content-Disposition": "attachment; filename=policy.pdf", "Cache-Control": "no-store",
    })


@router.put("/{version_id}/rename")
def rename_version(version_id: VersionId, body: Rename, db: Database, admin: Admin):
    """Change the document key and version label of a version in any status (the clauses are not touched)."""
    version = load_version(db, version_id, lock=True)
    try:
        db.execute(text("UPDATE rag_local_versions SET document_key = :key, version_label = :label WHERE id = :id"),
                   {"id": version_id, "key": body.document_key, "label": body.version_label})
        _audit(db, admin, "rename", version_id, old_document_key=version["document_key"],
               old_version_label=version["version_label"], document_key=body.document_key,
               version_label=body.version_label)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise error(409, "duplicate_version", "That document version already exists, or that document already has "
                    "an active version.") from exc
    return {"version_id": version_id, "document_key": body.document_key, "version_label": body.version_label}


@router.put("/{version_id}/review")
def review_draft(version_id: VersionId, body: Review, db: Database, admin: Admin):
    version = load_version(db, version_id, lock=True)
    if version["status"] != "draft":
        raise error(409, "not_draft", "Only draft versions can be edited.")
    if any(not clause.page_start <= clause.page_end <= version["page_count"] for clause in body.clauses):
        raise error(422, "invalid_page_range", "Clause pages must be within the original PDF.")
    db.execute(text("UPDATE rag_local_versions SET reviewed_clauses = CAST(:clauses AS jsonb) WHERE id = :id"),
               {"id": version_id, "clauses": json.dumps([clause.model_dump() for clause in body.clauses])})
    _audit(db, admin, "review", version_id, clause_count=len(body.clauses))
    db.commit()
    return {"status": "reviewed", "clause_count": len(body.clauses)}


@router.post("/{version_id}/index")
def index_reviewed_version(version_id: VersionId, db: Database, admin: Admin):
    version = load_version(db, version_id, lock=True)
    clauses = version["reviewed_clauses"]
    if version["status"] != "draft" or not clauses:
        raise error(409, "review_required", "Review a draft before indexing.")
    try:
        vectors = ai_adapter.embed([embedding_text(version["document_key"], clause["text"]) for clause in clauses],
                                    time.monotonic() + 120)
    except ai_adapter.AiUnavailable as exc:
        db.execute(text("UPDATE rag_local_versions SET index_error = :reason WHERE id = :id"),
                   {"id": version_id, "reason": str(exc)})
        _audit(db, admin, "index_failed", version_id, reason=str(exc))
        db.commit()
        raise error(503, "embedding_unavailable", "Local embedding service unavailable.") from exc
    for position, (clause, vector) in enumerate(zip(clauses, vectors, strict=True), 1):
        db.execute(text("""
            INSERT INTO rag_local_clauses (version_id, position, ref, page_start, page_end, clause_text, embedding)
            VALUES (:id, :position, :ref, :page_start, :page_end, :text, CAST(:embedding AS vector))
            """), {**clause, "id": version_id, "position": position, "embedding": json.dumps(vector)})
    db.execute(text("UPDATE rag_local_versions SET status = 'indexed', index_error = NULL WHERE id = :id"), {"id": version_id})
    _audit(db, admin, "index", version_id, clause_count=len(clauses))
    db.commit()
    return {"status": "indexed", "clause_count": len(clauses)}


@router.post("/{version_id}/activate")
def activate_version(version_id: VersionId, db: Database, admin: Admin, approval_confirmed: bool = False):
    if not approval_confirmed:
        raise error(422, "approval_required", "Confirm policy approval before activation.")
    document_key = load_version(db, version_id)["document_key"]
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": document_key})
    version = load_version(db, version_id, lock=True)
    if version["status"] not in ("indexed", "active"):
        raise error(409, "not_indexed", "Index the reviewed version before activation.")
    retired = db.execute(text("""
        UPDATE rag_local_versions SET status = 'retired'
        WHERE document_key = :key AND status = 'active' AND id <> :id
        RETURNING id
        """), {"key": document_key, "id": version_id}).scalars().all()
    db.execute(text("UPDATE rag_local_versions SET status = 'active', approved = true WHERE id = :id"), {"id": version_id})
    _audit(db, admin, "activate", version_id, document_key=document_key, approval_confirmed=True, retired=retired)
    db.commit()
    return {"status": "active", "version_id": version_id}


@router.post("/{version_id}/retire")
def retire_version(version_id: VersionId, db: Database, admin: Admin):
    version = load_version(db, version_id, lock=True)
    if version["status"] == "retired":
        raise error(409, "already_retired", "This version is already retired.")
    db.execute(text("UPDATE rag_local_versions SET status = 'retired' WHERE id = :id"), {"id": version_id})
    _audit(db, admin, "retire", version_id, previous_status=version["status"])
    db.commit()
    return {"status": "retired", "version_id": version_id}


@router.post("/retrieval-demo")
def retrieve_active_clauses(body: RetrievalQuery, db: Database):
    try:
        vector, = ai_adapter.embed([body.complaint])
    except ai_adapter.AiUnavailable as exc:
        raise error(503, "embedding_unavailable", "Local embedding service unavailable.") from exc
    return {"clauses": policy_rag.find_clauses(db, vector, limit=5, complaint=body.complaint)}
