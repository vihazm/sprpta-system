"""reported complaint details and unknown-bus routing

Adds nullable columns for what the complainant reported (names, route, fare, ticket, notes). They are the
complaint's own words and never verified master data. Also relaxes routed_has_details: a forwarded complaint needs
a vehicle record OR the bus number as reported, with the responsible area chosen by the officer.

Additive and reversible: no existing column, row or table is changed apart from that one constraint.

Revision ID: 0015
Revises: 0014
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: Union[str, Sequence[str], None] = "0014"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

ROUTED = "('forwarded', 'under_review', 'awaiting_implementation', 'done_awaiting_approval', 'escalated', 'closed')"
COLUMNS = [
    ("reported_driver_name", sa.Text()),
    ("reported_conductor_name", sa.Text()),
    ("reported_owner_name", sa.Text()),
    ("reported_route_number", sa.Text()),
    ("reported_route_name", sa.Text()),
    ("reported_origin", sa.Text()),
    ("reported_destination", sa.Text()),
    ("reported_fare", sa.Numeric(10, 2)),
    ("ticket_number", sa.Text()),
    ("special_notes", sa.Text()),
]


def upgrade() -> None:
    for name, kind in COLUMNS:
        op.add_column("complaints", sa.Column(name, kind, nullable=True))
    op.create_check_constraint("reported_fare_not_negative", "complaints", "reported_fare IS NULL OR reported_fare >= 0")
    op.drop_constraint(op.f("ck_complaints_routed_has_details"), "complaints", type_="check")
    op.create_check_constraint(
        "routed_has_details",
        "complaints",
        f"status NOT IN {ROUTED} OR (severity_id IS NOT NULL AND category_id IS NOT NULL AND medium_id IS NOT NULL "
        "AND (vehicle_id IS NOT NULL OR vehicle_number_entered IS NOT NULL) AND area_id IS NOT NULL "
        "AND assigned_l2_user_id IS NOT NULL)",
    )


def downgrade() -> None:
    # Restoring the stricter rule fails if a complaint without a vehicle record has been forwarded since: those
    # rows must be handled first, so the failure is left visible rather than hidden.
    op.drop_constraint(op.f("ck_complaints_routed_has_details"), "complaints", type_="check")
    op.create_check_constraint(
        "routed_has_details",
        "complaints",
        f"status NOT IN {ROUTED} OR (severity_id IS NOT NULL AND category_id IS NOT NULL AND medium_id IS NOT NULL "
        "AND vehicle_id IS NOT NULL AND area_id IS NOT NULL AND assigned_l2_user_id IS NOT NULL)",
    )
    op.drop_constraint(op.f("ck_complaints_reported_fare_not_negative"), "complaints", type_="check")
    for name, _ in reversed(COLUMNS):
        op.drop_column("complaints", name)
