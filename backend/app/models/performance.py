"""The performance ledger behind the Driver and Conductor Performance Leaderboard.

A score is never stored as an input. `performance_events` is the authoritative, append-only ledger of deductions and
reversals; `performance_profiles.current_score` is only a projection of it and can be rebuilt at any time. The rules
live in a versioned policy (`performance_scoring_policies` and `performance_scoring_rules`). See backend/PERFORMANCE.md.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    Text,
    UniqueConstraint,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import DecisionAction
from app.db.base import Base
from app.db.types import DecisionActionType

ROLES = ("driver", "conductor")
EVENT_TYPES = ("deduction", "zero_outcome", "pending_attribution", "attribution", "reversal")
BANDS = ("excellent", "good", "satisfactory", "needs_improvement", "critical")


class PerformanceScoringPolicy(Base):
    """A version of the scoring rules. Exactly one is active; an old version is kept so old events stay explainable."""

    __tablename__ = "performance_scoring_policies"
    __table_args__ = (
        CheckConstraint("status IN ('draft', 'active', 'retired')", name="known_status"),
        CheckConstraint("base_score > 0 AND base_score <= 100", name="base_score_in_range"),
        Index("uq_performance_policies_one_active", "status", unique=True, postgresql_where=text("status = 'active'")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, unique=True)
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="draft")
    is_demonstration: Mapped[bool] = mapped_column(Boolean, server_default=false())  # not an official SPRPTA policy
    base_score: Mapped[int] = mapped_column(Integer, server_default="100")
    period_start: Mapped[date] = mapped_column(Date)  # events effective before this day do not count
    # {"excellent": 90, "good": 75, "satisfactory": 60, "needs_improvement": 40}: the lowest score of each band.
    band_limits: Mapped[dict[str, Any]] = mapped_column(JSONB)
    review_below: Mapped[int] = mapped_column(Integer, server_default="60")  # "requires review" under this score
    limited_history_below: Mapped[int] = mapped_column(Integer, server_default="3")  # complaints
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PerformanceScoringRule(Base):
    """What one approved action costs. Matched on the Level 2 action type and, optionally, the severity rank."""

    __tablename__ = "performance_scoring_rules"
    __table_args__ = (
        UniqueConstraint("policy_id", "code", name="uq_performance_rules_policy_code"),
        CheckConstraint("points >= 0", name="points_not_negative"),
        CheckConstraint(
            "severity_rank_min IS NULL OR severity_rank_max IS NULL OR severity_rank_min <= severity_rank_max",
            name="rank_range_ordered",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    policy_id: Mapped[int] = mapped_column(ForeignKey("performance_scoring_policies.id"))
    code: Mapped[str] = mapped_column(Text)  # verbal_warning, written_warning, formal_notice, fine, suspension, ...
    label: Mapped[str] = mapped_column(Text)
    decision_action: Mapped[DecisionAction | None] = mapped_column(DecisionActionType)  # null: any action
    # severities.rank: 1 = most severe. Null on either side leaves that side open.
    severity_rank_min: Mapped[int | None] = mapped_column(SmallInteger)
    severity_rank_max: Mapped[int | None] = mapped_column(SmallInteger)
    points: Mapped[int] = mapped_column(Integer)


class PerformanceProfile(Base):
    """One per person and role. current_score is a projection of the ledger, never edited directly."""

    __tablename__ = "performance_profiles"
    __table_args__ = (
        UniqueConstraint("person_id", "role", name="uq_performance_profiles_person_role"),
        CheckConstraint("role IN ('driver', 'conductor')", name="known_role"),
        CheckConstraint("current_score >= 0 AND current_score <= 100", name="score_in_range"),
        Index("ix_performance_profiles_role_score", "role", "current_score"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    person_id: Mapped[int] = mapped_column(ForeignKey("people.id"))
    role: Mapped[str] = mapped_column(Text)
    area_id: Mapped[int | None] = mapped_column(ForeignKey("areas.id"))  # the area the person mostly appears in
    current_score: Mapped[int] = mapped_column(Integer, server_default="100")
    band: Mapped[str] = mapped_column(Text, server_default="excellent")
    active_points: Mapped[int] = mapped_column(Integer, server_default="0")  # what is currently deducted
    event_count: Mapped[int] = mapped_column(Integer, server_default="0")
    policy_id: Mapped[int | None] = mapped_column(ForeignKey("performance_scoring_policies.id"))
    last_event_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    calculated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class PerformanceEvent(Base):
    """The authoritative ledger. Append-only: a correction is a new row that reverses (references) the old one.

    points is what the event deducts (reversal: the negative of the event it reverses). A pending_attribution event
    has no person yet and counts for nobody until an attribution event, which references it, names the person.
    """

    __tablename__ = "performance_events"
    __table_args__ = (
        CheckConstraint("role IN ('driver', 'conductor')", name="known_role"),
        CheckConstraint(
            "event_type IN ('deduction', 'zero_outcome', 'pending_attribution', 'attribution', 'reversal')",
            name="known_type",
        ),
        CheckConstraint("event_type NOT IN ('deduction', 'zero_outcome', 'attribution') OR person_id IS NOT NULL", name="counted_has_person"),
        CheckConstraint("event_type <> 'pending_attribution' OR person_id IS NULL", name="pending_has_no_person"),
        CheckConstraint("(event_type = 'reversal') = (reversal_of_event_id IS NOT NULL)", name="reversal_references_event"),
        CheckConstraint("(event_type = 'attribution') = (attributed_from_event_id IS NOT NULL)", name="attribution_references_event"),
        CheckConstraint("event_type = 'reversal' OR points >= 0", name="only_reversal_negative"),
        CheckConstraint("event_type <> 'reversal' OR points <= 0", name="reversal_not_positive"),
        UniqueConstraint("idempotency_key", name="uq_performance_events_idempotency_key"),
        Index("ix_performance_events_person_effective", "person_id", "effective_at"),
        Index("ix_performance_events_complaint", "complaint_id"),
        # An event can be reversed once, and a pending event attributed once.
        Index("uq_performance_events_one_reversal", "reversal_of_event_id", unique=True, postgresql_where=text("reversal_of_event_id IS NOT NULL")),
        Index("uq_performance_events_one_attribution", "attributed_from_event_id", unique=True, postgresql_where=text("attributed_from_event_id IS NOT NULL")),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    person_id: Mapped[int | None] = mapped_column(ForeignKey("people.id"))
    role: Mapped[str] = mapped_column(Text)
    complaint_id: Mapped[int] = mapped_column(ForeignKey("complaints.id"))
    decision_id: Mapped[int | None] = mapped_column(ForeignKey("case_decisions.id"))
    violation_ref: Mapped[str] = mapped_column(Text)  # the confirmed violation, e.g. "complaint:123"
    action: Mapped[DecisionAction | None] = mapped_column(DecisionActionType)  # the approved action behind it
    policy_id: Mapped[int] = mapped_column(ForeignKey("performance_scoring_policies.id"))
    rule_id: Mapped[int | None] = mapped_column(ForeignKey("performance_scoring_rules.id"))
    points: Mapped[int] = mapped_column(Integer)
    event_type: Mapped[str] = mapped_column(Text)
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    reversal_of_event_id: Mapped[int | None] = mapped_column(ForeignKey("performance_events.id"))
    attributed_from_event_id: Mapped[int | None] = mapped_column(ForeignKey("performance_events.id"))
    idempotency_key: Mapped[str] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    created_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.clock_timestamp())
