"""Policy clauses for Level 2 and Level 3 officers: /api/l2/policies and /api/l3/policies.

An officer can search the policies in force, and see any clause they may read (in force, or shown in one of their own
AI suggestions) highlighted on its page, as an image or in the original PDF.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Path as PathParam, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import error, get_current_principal, require_roles
from app.db.session import get_db
from app.schemas.admin_users import MAX_ID, NoNul
from app.services import ai_adapter, policy_pages, policy_rag
from app.services.auth_service import Principal

Id = Annotated[int, PathParam(ge=1, le=MAX_ID)]
Officer = Annotated[Principal, Depends(get_current_principal)]
Database = Annotated[Session, Depends(get_db)]
HEADERS = {"Cache-Control": "private, max-age=600", "X-Content-Type-Options": "nosniff"}


class SearchBody(BaseModel):
    query: Annotated[str, NoNul, Field(min_length=3, max_length=1000)]


def _clause(db: Session, officer: Principal, version_id: int, position: int) -> dict:
    clause = policy_rag.officer_clause(db, officer.id, version_id, position)
    if clause is None:
        raise error(404, "not_found", "Policy clause not found.")
    return clause


def search_policies(body: SearchBody, officer: Officer, db: Database) -> dict:
    try:
        return {"clauses": policy_rag.search(db, body.query)}
    except (ai_adapter.AiUnavailable, ai_adapter.AiTimeout) as exc:
        raise error(503, "ai_unavailable", "Policy search is unavailable. Try again later.") from exc


def page_preview(
    version_id: Id, position: Id, officer: Officer, db: Database, page: Annotated[int, Query(ge=1, le=10_000)],
) -> Response:
    clause = _clause(db, officer, version_id, position)
    if not clause["page_start"] <= page <= clause["page_end"]:
        raise error(404, "not_found", "The clause is not on that page.")
    try:
        image = policy_pages.page_preview(bytes(clause["pdf_bytes"]), clause["clause_text"], page)
    except ValueError as exc:
        raise error(404, "not_found", "The clause is not on that page.") from exc
    return Response(image, media_type="image/png", headers=HEADERS)


def highlighted_pdf(version_id: Id, position: Id, officer: Officer, db: Database) -> Response:
    clause = _clause(db, officer, version_id, position)
    try:
        content = policy_pages.highlighted_pdf(
            bytes(clause["pdf_bytes"]), clause["clause_text"], clause["page_start"], clause["page_end"],
        )
    except ValueError as exc:
        raise error(404, "not_found", "The clause is not on that page.") from exc
    name = "".join(ch for ch in clause["filename"] if ch.isalnum() or ch in "._- ") or "policy.pdf"
    return Response(content, media_type="application/pdf", headers={
        **HEADERS,
        # inline: opens in the browser's PDF viewer, which can jump to the clause's page (#page=N)
        "Content-Disposition": f'inline; filename="{name}"',
    })


def _router(role: str) -> APIRouter:
    router = APIRouter(prefix=f"/api/{role}/policies", tags=[role], dependencies=[Depends(require_roles(role))])
    router.add_api_route("/search", search_policies, methods=["POST"])
    router.add_api_route("/{version_id}/clauses/{position}/preview", page_preview, methods=["GET"])
    router.add_api_route("/{version_id}/clauses/{position}/pdf", highlighted_pdf, methods=["GET"])
    return router


l2_router = _router("l2")
l3_router = _router("l3")
