"""Find the policy clauses that match a complaint.

Only clauses of ACTIVE, approved policy versions are searched.
"""

import json

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import settings

CLAUSE_LIMIT = 3


def find_clauses(db: Session, vector: list[float], limit: int = CLAUSE_LIMIT) -> list[dict]:
    rows = db.execute(
        text("""
            SELECT v.id AS version_id, v.document_key, v.version_label, v.filename,
                   c.position, c.ref, c.page_start, c.page_end, c.clause_text,
                   1 - (c.embedding <=> CAST(:query AS vector)) AS similarity
            FROM rag_local_clauses c JOIN rag_local_versions v ON v.id = c.version_id
            WHERE v.status = 'active' AND v.approved
              AND 1 - (c.embedding <=> CAST(:query AS vector)) >= :minimum
            ORDER BY c.embedding <=> CAST(:query AS vector), v.id, c.position
            LIMIT :limit
            """),
        {"query": json.dumps(vector), "minimum": settings.ai_min_similarity, "limit": limit},
    ).mappings().all()
    return [dict(row) for row in rows]
