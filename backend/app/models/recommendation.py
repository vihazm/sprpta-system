from datetime import date, datetime

from sqlalchemy import BigInteger, CheckConstraint, Date, DateTime, ForeignKey, Identity, Index, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.enums import RecommendationStatus, RecommendationType
from app.db.base import Base
from app.db.types import RecommendationStatusType, RecommendationTypeType


class Recommendation(Base):
    """DB doc 4.1: improvement suggestions and commendations entered by L1, or sent from the portal.

    Visible to L2 and L3 only, and only L3 changes the status. The field list
    is not in the client's knowledge base, so these columns are proposals.

    A portal suggestion (complainant_account_id set) first waits for the Level 1
    check, like a portal complaint: until Level 1 accepts it, entered_by_user_id
    is empty and the register does not show it. Level 1 may reject it instead.
    """

    __tablename__ = "recommendations"
    __table_args__ = (
        # Only a commendation names a person.
        CheckConstraint(
            "recommendation_type = 'commendation' OR subject_person_id IS NULL",
            name="person_only_for_commendation",
        ),
        CheckConstraint(
            "status <> 'commendation_verified' OR recommendation_type = 'commendation'",
            name="verified_only_for_commendation",
        ),
        CheckConstraint(
            "entered_by_user_id IS NOT NULL OR complainant_account_id IS NOT NULL",
            name="entered_by_staff_or_portal",
        ),
        CheckConstraint(
            "rejected_at IS NULL OR (rejection_reason IS NOT NULL AND entered_by_user_id IS NULL)",
            name="rejected_with_reason",
        ),
        Index(
            "ix_recommendations_complainant_account_id",
            "complainant_account_id",
            postgresql_where=text("complainant_account_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    recommendation_type: Mapped[RecommendationType] = mapped_column(RecommendationTypeType)
    status: Mapped[RecommendationStatus] = mapped_column(RecommendationStatusType, server_default="new")
    title: Mapped[str] = mapped_column(Text)
    details: Mapped[str] = mapped_column(Text)
    medium_id: Mapped[int | None] = mapped_column(ForeignKey("complaint_mediums.id"))  # how it reached SPRPTA
    received_date: Mapped[date | None] = mapped_column(Date)
    subject_person_id: Mapped[int | None] = mapped_column(ForeignKey("people.id"))  # the person commended
    # the L1 who entered it, or who accepted it from the portal; empty while a portal suggestion waits for the check
    entered_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))
    complainant_account_id: Mapped[int | None] = mapped_column(ForeignKey("complainant_accounts.id"))  # sent from the portal
    person_note: Mapped[str | None] = mapped_column(Text)  # who the complainant praises, in their own words
    checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # Level 1 accepted the portal suggestion
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # Level 1 did not accept it
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # deleted by the complainant before the check
    status_changed_by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"))  # must be an L3 user
    status_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # the rating counts commendations by this date
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
