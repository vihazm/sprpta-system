"""portal_suggestions

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-04 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0012'
down_revision: Union[str, Sequence[str], None] = '0011'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """A complainant can send an improvement suggestion or a commendation from the portal.

    It waits for the Level 1 check (as a portal complaint does) before it joins the recommendation register, so a
    portal row has no "entered by" user until Level 1 accepts it.
    """
    op.add_column('recommendations', sa.Column('complainant_account_id', sa.BigInteger(), nullable=True))
    op.create_foreign_key(
        op.f('fk_recommendations_complainant_account_id_complainant_accounts'),
        'recommendations', 'complainant_accounts', ['complainant_account_id'], ['id'],
    )
    op.add_column('recommendations', sa.Column('person_note', sa.Text(), nullable=True))
    op.add_column('recommendations', sa.Column('checked_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('recommendations', sa.Column('rejected_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('recommendations', sa.Column('rejection_reason', sa.Text(), nullable=True))
    op.add_column('recommendations', sa.Column('withdrawn_at', sa.DateTime(timezone=True), nullable=True))
    op.alter_column('recommendations', 'entered_by_user_id', existing_type=sa.BigInteger(), nullable=True)
    op.create_check_constraint(
        op.f('ck_recommendations_entered_by_staff_or_portal'),
        'recommendations',
        "entered_by_user_id IS NOT NULL OR complainant_account_id IS NOT NULL",
    )
    op.create_check_constraint(
        op.f('ck_recommendations_rejected_with_reason'),
        'recommendations',
        "rejected_at IS NULL OR (rejection_reason IS NOT NULL AND entered_by_user_id IS NULL)",
    )
    op.create_index(
        'ix_recommendations_complainant_account_id', 'recommendations', ['complainant_account_id'],
        postgresql_where=sa.text('complainant_account_id IS NOT NULL'),
    )


def downgrade() -> None:
    """Downgrade schema. Portal suggestions that were never accepted have no staff author and are removed."""
    op.drop_index('ix_recommendations_complainant_account_id', table_name='recommendations')
    op.drop_constraint(op.f('ck_recommendations_rejected_with_reason'), 'recommendations', type_='check')
    op.drop_constraint(op.f('ck_recommendations_entered_by_staff_or_portal'), 'recommendations', type_='check')
    op.execute("DELETE FROM recommendations WHERE entered_by_user_id IS NULL")
    op.alter_column('recommendations', 'entered_by_user_id', existing_type=sa.BigInteger(), nullable=False)
    op.drop_column('recommendations', 'withdrawn_at')
    op.drop_column('recommendations', 'rejection_reason')
    op.drop_column('recommendations', 'rejected_at')
    op.drop_column('recommendations', 'checked_at')
    op.drop_column('recommendations', 'person_note')
    op.drop_constraint(
        op.f('fk_recommendations_complainant_account_id_complainant_accounts'), 'recommendations', type_='foreignkey'
    )
    op.drop_column('recommendations', 'complainant_account_id')
