"""performance leaderboard: scoring policies, rules, profiles and the event ledger

Additive only: four new tables, an append-only trigger on the ledger, the demonstration policy (version 1) with its
rules, and a profile at 100 for every active driver and conductor already on record. No existing table is changed.

Revision ID: 0013
Revises: 0012
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0013"
down_revision: Union[str, Sequence[str], None] = "0012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_action = postgresql.ENUM(name="decision_action", create_type=False)

# (code, label, decision_action, severity_rank_min, severity_rank_max, points). Severity rank 1 is the most severe.
RULES = [
    ("no_action", "No action taken", "no_action", None, None, 0),
    ("verbal_warning", "Verbal warning", "warning", 4, None, 2),
    ("written_warning", "Written warning", "warning", 3, 3, 5),
    ("formal_notice", "Formal notice", "warning", None, 2, 8),
    ("fine", "Approved fine", "fine", None, None, 10),
    ("suspension", "Serious violation with approved suspension", "suspension", None, None, 20),
    ("licence_action", "Critical violation with licence or permit action", "legal_action", None, None, 30),
]


def upgrade() -> None:
    op.create_table(
        "performance_scoring_policies",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default="draft", nullable=False),
        sa.Column("is_demonstration", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("base_score", sa.Integer(), server_default="100", nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("band_limits", postgresql.JSONB(), nullable=False),
        sa.Column("review_below", sa.Integer(), server_default="60", nullable=False),
        sa.Column("limited_history_below", sa.Integer(), server_default="3", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_performance_scoring_policies")),
        sa.UniqueConstraint("version", name=op.f("uq_performance_scoring_policies_version")),
        sa.CheckConstraint("status IN ('draft', 'active', 'retired')", name=op.f("ck_performance_scoring_policies_known_status")),
        sa.CheckConstraint("base_score > 0 AND base_score <= 100", name=op.f("ck_performance_scoring_policies_base_score_in_range")),
    )
    op.create_index(
        "uq_performance_policies_one_active", "performance_scoring_policies", ["status"], unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )

    op.create_table(
        "performance_scoring_rules",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("policy_id", sa.BigInteger(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("decision_action", _action, nullable=True),
        sa.Column("severity_rank_min", sa.SmallInteger(), nullable=True),
        sa.Column("severity_rank_max", sa.SmallInteger(), nullable=True),
        sa.Column("points", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_performance_scoring_rules")),
        sa.ForeignKeyConstraint(["policy_id"], ["performance_scoring_policies.id"], name=op.f("fk_performance_scoring_rules_policy_id_performance_scoring_policies")),
        sa.UniqueConstraint("policy_id", "code", name="uq_performance_rules_policy_code"),
        sa.CheckConstraint("points >= 0", name=op.f("ck_performance_scoring_rules_points_not_negative")),
        sa.CheckConstraint(
            "severity_rank_min IS NULL OR severity_rank_max IS NULL OR severity_rank_min <= severity_rank_max",
            name=op.f("ck_performance_scoring_rules_rank_range_ordered"),
        ),
    )

    op.create_table(
        "performance_profiles",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("person_id", sa.BigInteger(), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("area_id", sa.BigInteger(), nullable=True),
        sa.Column("current_score", sa.Integer(), server_default="100", nullable=False),
        sa.Column("band", sa.Text(), server_default="excellent", nullable=False),
        sa.Column("active_points", sa.Integer(), server_default="0", nullable=False),
        sa.Column("event_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("policy_id", sa.BigInteger(), nullable=True),
        sa.Column("last_event_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("calculated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_performance_profiles")),
        sa.ForeignKeyConstraint(["person_id"], ["people.id"], name=op.f("fk_performance_profiles_person_id_people")),
        sa.ForeignKeyConstraint(["area_id"], ["areas.id"], name=op.f("fk_performance_profiles_area_id_areas")),
        sa.ForeignKeyConstraint(["policy_id"], ["performance_scoring_policies.id"], name=op.f("fk_performance_profiles_policy_id_performance_scoring_policies")),
        sa.UniqueConstraint("person_id", "role", name="uq_performance_profiles_person_role"),
        sa.CheckConstraint("role IN ('driver', 'conductor')", name=op.f("ck_performance_profiles_known_role")),
        sa.CheckConstraint("current_score >= 0 AND current_score <= 100", name=op.f("ck_performance_profiles_score_in_range")),
    )
    op.create_index("ix_performance_profiles_role_score", "performance_profiles", ["role", "current_score"])

    op.create_table(
        "performance_events",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=True), nullable=False),
        sa.Column("person_id", sa.BigInteger(), nullable=True),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("complaint_id", sa.BigInteger(), nullable=False),
        sa.Column("decision_id", sa.BigInteger(), nullable=True),
        sa.Column("violation_ref", sa.Text(), nullable=False),
        sa.Column("action", _action, nullable=True),
        sa.Column("policy_id", sa.BigInteger(), nullable=False),
        sa.Column("rule_id", sa.BigInteger(), nullable=True),
        sa.Column("points", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("effective_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reversal_of_event_id", sa.BigInteger(), nullable=True),
        sa.Column("attributed_from_event_id", sa.BigInteger(), nullable=True),
        sa.Column("idempotency_key", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_by_user_id", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.clock_timestamp(), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_performance_events")),
        sa.ForeignKeyConstraint(["person_id"], ["people.id"], name=op.f("fk_performance_events_person_id_people")),
        sa.ForeignKeyConstraint(["complaint_id"], ["complaints.id"], name=op.f("fk_performance_events_complaint_id_complaints")),
        sa.ForeignKeyConstraint(["decision_id"], ["case_decisions.id"], name=op.f("fk_performance_events_decision_id_case_decisions")),
        sa.ForeignKeyConstraint(["policy_id"], ["performance_scoring_policies.id"], name=op.f("fk_performance_events_policy_id_performance_scoring_policies")),
        sa.ForeignKeyConstraint(["rule_id"], ["performance_scoring_rules.id"], name=op.f("fk_performance_events_rule_id_performance_scoring_rules")),
        sa.ForeignKeyConstraint(["reversal_of_event_id"], ["performance_events.id"], name=op.f("fk_performance_events_reversal_of_event_id_performance_events")),
        sa.ForeignKeyConstraint(["attributed_from_event_id"], ["performance_events.id"], name=op.f("fk_performance_events_attributed_from_event_id_performance_events")),
        sa.ForeignKeyConstraint(["created_by_user_id"], ["users.id"], name=op.f("fk_performance_events_created_by_user_id_users")),
        sa.UniqueConstraint("idempotency_key", name="uq_performance_events_idempotency_key"),
        sa.CheckConstraint("role IN ('driver', 'conductor')", name=op.f("ck_performance_events_known_role")),
        sa.CheckConstraint(
            "event_type IN ('deduction', 'zero_outcome', 'pending_attribution', 'attribution', 'reversal')",
            name=op.f("ck_performance_events_known_type"),
        ),
        sa.CheckConstraint(
            "event_type NOT IN ('deduction', 'zero_outcome', 'attribution') OR person_id IS NOT NULL",
            name=op.f("ck_performance_events_counted_has_person"),
        ),
        sa.CheckConstraint("event_type <> 'pending_attribution' OR person_id IS NULL", name=op.f("ck_performance_events_pending_has_no_person")),
        sa.CheckConstraint("(event_type = 'reversal') = (reversal_of_event_id IS NOT NULL)", name=op.f("ck_performance_events_reversal_references_event")),
        sa.CheckConstraint("(event_type = 'attribution') = (attributed_from_event_id IS NOT NULL)", name=op.f("ck_performance_events_attribution_references_event")),
        sa.CheckConstraint("event_type = 'reversal' OR points >= 0", name=op.f("ck_performance_events_only_reversal_negative")),
        sa.CheckConstraint("event_type <> 'reversal' OR points <= 0", name=op.f("ck_performance_events_reversal_not_positive")),
    )
    op.create_index("ix_performance_events_person_effective", "performance_events", ["person_id", "effective_at"])
    op.create_index("ix_performance_events_complaint", "performance_events", ["complaint_id"])
    op.create_index(
        "uq_performance_events_one_reversal", "performance_events", ["reversal_of_event_id"], unique=True,
        postgresql_where=sa.text("reversal_of_event_id IS NOT NULL"),
    )
    op.create_index(
        "uq_performance_events_one_attribution", "performance_events", ["attributed_from_event_id"], unique=True,
        postgresql_where=sa.text("attributed_from_event_id IS NOT NULL"),
    )

    # The ledger is append-only, like audit_log: a correction is a new, reversing row.
    op.execute(
        """
        CREATE FUNCTION performance_events_block_changes() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'performance_events is append-only: % is not allowed', TG_OP;
        END;
        $$
        """
    )
    op.execute(
        "CREATE TRIGGER performance_events_append_only BEFORE UPDATE OR DELETE ON performance_events "
        "FOR EACH ROW EXECUTE FUNCTION performance_events_block_changes()"
    )

    # The demonstration policy. Not an official SPRPTA policy; the points and bands can be changed with a new version.
    bind = op.get_bind()
    policy_id = bind.execute(
        sa.text(
            "INSERT INTO performance_scoring_policies (version, name, description, status, is_demonstration, base_score, "
            "period_start, band_limits, review_below, limited_history_below, activated_at) VALUES "
            "(1, 'Demonstration policy v1', 'Demonstration rules for the performance leaderboard. Not an official SPRPTA policy.', "
            "'active', true, 100, DATE '2026-01-01', CAST(:bands AS jsonb), 60, 3, now()) RETURNING id"
        ),
        {"bands": '{"excellent": 90, "good": 75, "satisfactory": 60, "needs_improvement": 40}'},
    ).scalar_one()
    for code, label, action, rank_min, rank_max, points in RULES:
        bind.execute(
            sa.text(
                "INSERT INTO performance_scoring_rules (policy_id, code, label, decision_action, severity_rank_min, "
                "severity_rank_max, points) VALUES (:p, :c, :l, CAST(:a AS decision_action), :mn, :mx, :pts)"
            ),
            {"p": policy_id, "c": code, "l": label, "a": action, "mn": rank_min, "mx": rank_max, "pts": points},
        )
    # Every registered driver and conductor starts at 100.
    bind.execute(
        sa.text(
            "INSERT INTO performance_profiles (person_id, role, current_score, band, policy_id) "
            "SELECT id, CAST(person_type AS text), 100, 'excellent', :p FROM people "
            "WHERE person_type IN ('driver', 'conductor') AND is_active"
        ),
        {"p": policy_id},
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS performance_events_append_only ON performance_events")
    op.execute("DROP FUNCTION IF EXISTS performance_events_block_changes()")
    op.drop_table("performance_events")
    op.drop_table("performance_profiles")
    op.drop_table("performance_scoring_rules")
    op.drop_table("performance_scoring_policies")
