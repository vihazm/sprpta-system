"""ai_calls

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-25 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0015'
down_revision: Union[str, Sequence[str], None] = '0014'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """One row per request to the AI model, for the System health page."""
    op.create_table(
        'ai_calls',
        sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column('kind', sa.Text(), nullable=False),
        sa.Column('outcome', sa.Text(), nullable=False),
        sa.Column('duration_ms', sa.Integer(), nullable=False),
        sa.Column('called_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint("outcome IN ('ok', 'timeout', 'failed')", name=op.f('ck_ai_calls_known_outcome')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_ai_calls')),
    )
    op.create_index('ix_ai_calls_called_at', 'ai_calls', ['called_at'])


def downgrade() -> None:
    op.drop_table('ai_calls')
