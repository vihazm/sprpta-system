"""reported_details

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-23 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = '0013'
down_revision: Union[str, Sequence[str], None] = '0012'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_TEXT_COLUMNS = (
    'reported_driver_name', 'reported_conductor_name', 'reported_owner_name', 'reported_route_number',
    'reported_route_name', 'reported_origin', 'reported_destination', 'reported_ticket_number', 'reported_notes',
)


def upgrade() -> None:
    """Optional details a complainant reported that no record confirms."""
    for name in _TEXT_COLUMNS:
        op.add_column('complaints', sa.Column(name, sa.Text(), nullable=True))
    op.add_column('complaints', sa.Column('reported_fare', sa.Numeric(10, 2), nullable=True))
    op.create_check_constraint(
        op.f('ck_complaints_reported_fare_not_negative'), 'complaints', 'reported_fare >= 0'
    )


def downgrade() -> None:
    op.drop_constraint(op.f('ck_complaints_reported_fare_not_negative'), 'complaints', type_='check')
    op.drop_column('complaints', 'reported_fare')
    for name in reversed(_TEXT_COLUMNS):
        op.drop_column('complaints', name)
