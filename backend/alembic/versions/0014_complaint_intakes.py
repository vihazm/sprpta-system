"""complaint_intakes

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-23 13:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

# revision identifiers, used by Alembic.
revision: str = '0014'
down_revision: Union[str, Sequence[str], None] = '0013'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _id() -> sa.Column:
    return sa.Column('id', sa.BigInteger(), sa.Identity(always=True), nullable=False)


def _now(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False)


def upgrade() -> None:
    """Originals given to the complaint reader, each reading of them and the officer's corrections."""
    op.create_table(
        'complaint_intakes',
        _id(),
        sa.Column('source_type', sa.Text(), nullable=False),
        sa.Column('original', sa.LargeBinary(), nullable=False),
        sa.Column('content_hash', sa.Text(), nullable=False),
        sa.Column('message_id', sa.Text(), nullable=True),
        sa.Column('received_on', sa.Date(), nullable=False),
        sa.Column('created_by_user_id', sa.BigInteger(), nullable=False),
        sa.Column('complaint_id', sa.BigInteger(), nullable=True),
        _now('created_at'),
        sa.CheckConstraint(
            "source_type IN ('text', 'email', 'photo')",
            name=op.f('ck_complaint_intakes_known_source_type'),
        ),
        sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id'],
                                name=op.f('fk_complaint_intakes_created_by_user_id_users')),
        sa.ForeignKeyConstraint(['complaint_id'], ['complaints.id'], ondelete='SET NULL',
                                name=op.f('fk_complaint_intakes_complaint_id_complaints')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_complaint_intakes')),
    )
    op.create_index('uq_complaint_intakes_message_id', 'complaint_intakes', ['message_id'], unique=True,
                    postgresql_where=sa.text('message_id IS NOT NULL'))
    op.create_index('uq_complaint_intakes_email_hash', 'complaint_intakes', ['content_hash'], unique=True,
                    postgresql_where=sa.text("source_type = 'email'"))
    op.create_index('ix_complaint_intakes_officer', 'complaint_intakes', ['created_by_user_id', 'complaint_id'])

    op.create_table(
        'complaint_intake_readings',
        _id(),
        sa.Column('intake_id', sa.BigInteger(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('reader', sa.Text(), nullable=False),
        sa.Column('fields', JSONB(), nullable=False),
        _now('created_at'),
        sa.ForeignKeyConstraint(['intake_id'], ['complaint_intakes.id'], ondelete='CASCADE',
                                name=op.f('fk_complaint_intake_readings_intake_id_complaint_intakes')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_complaint_intake_readings')),
        sa.UniqueConstraint('intake_id', 'version', name='uq_complaint_intake_readings_intake_version'),
    )

    op.create_table(
        'complaint_intake_corrections',
        _id(),
        sa.Column('intake_id', sa.BigInteger(), nullable=False),
        sa.Column('field', sa.Text(), nullable=False),
        sa.Column('read_value', sa.Text(), nullable=False),
        sa.Column('corrected_value', sa.Text(), nullable=False),
        sa.Column('corrected_by_user_id', sa.BigInteger(), nullable=False),
        _now('corrected_at'),
        sa.ForeignKeyConstraint(['intake_id'], ['complaint_intakes.id'], ondelete='CASCADE',
                                name=op.f('fk_complaint_intake_corrections_intake_id_complaint_intakes')),
        sa.ForeignKeyConstraint(['corrected_by_user_id'], ['users.id'],
                                name=op.f('fk_complaint_intake_corrections_corrected_by_user_id_users')),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_complaint_intake_corrections')),
    )
    op.create_index('ix_complaint_intake_corrections_intake', 'complaint_intake_corrections', ['intake_id'])


def downgrade() -> None:
    op.drop_table('complaint_intake_corrections')
    op.drop_table('complaint_intake_readings')
    op.drop_table('complaint_intakes')
