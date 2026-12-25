"""ai_policy_tables

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-25 12:30:00.000000

The policy documents and AI suggestion tables, until now made by app/scripts/setup_ai1_local.sql. A database that
already ran the script keeps its tables and data. They need the pgvector extension: where it cannot be created this
migration only warns, so the rest of the system still installs, and the script can be run once pgvector is there.
"""
import logging
from pathlib import Path
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0016'
down_revision: Union[str, Sequence[str], None] = '0015'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SCRIPT = Path(__file__).resolve().parents[2] / "app/scripts/setup_ai1_local.sql"
TABLES = ("ai_suggestion_clauses", "ai_suggestions", "rag_local_clauses", "rag_local_versions")
log = logging.getLogger("alembic.runtime.migration")


def upgrade() -> None:
    connection = op.get_bind()
    try:
        with connection.begin_nested():
            connection.execute(sa.text("CREATE EXTENSION IF NOT EXISTS vector"))
    except sa.exc.DBAPIError:
        log.warning("pgvector is not available, so the policy and AI suggestion tables were not created.")
        return
    # The script has its own BEGIN and COMMIT; the migration already runs in a transaction.
    lines = SCRIPT.read_text(encoding="utf-8-sig").splitlines()
    connection.exec_driver_sql("\n".join(line for line in lines if line.strip() not in ("BEGIN;", "COMMIT;")))


def downgrade() -> None:
    """Drop the tables only when they are empty: uploaded policies and suggestions are never thrown away."""
    connection = op.get_bind()
    existing = [t for t in TABLES if connection.scalar(sa.text("SELECT to_regclass(:t)"), {"t": t})]
    if any(connection.scalar(sa.text(f"SELECT EXISTS (SELECT 1 FROM {t})")) for t in existing):
        log.warning("The AI tables hold data, so they were left in place.")
        return
    for table in existing:
        op.drop_table(table)
