"""What the complaint reader was given, what it read from it and what the officer corrected.

The original is never changed; every reading is a new version and corrections are kept apart from both.
"""

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    LargeBinary,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ComplaintIntake(Base):
    """One text, email or photo an officer gave the reader."""

    __tablename__ = "complaint_intakes"
    __table_args__ = (
        CheckConstraint("source_type IN ('text', 'email', 'photo')", name="known_source_type"),
        # The same email cannot be imported twice, by its message ID or by its content.
        Index(
            "uq_complaint_intakes_message_id", "message_id", unique=True,
            postgresql_where=text("message_id IS NOT NULL"),
        ),
        Index(
            "uq_complaint_intakes_email_hash", "content_hash", unique=True,
            postgresql_where=text("source_type = 'email'"),
        ),
        Index("ix_complaint_intakes_officer", "created_by_user_id", "complaint_id"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    source_type: Mapped[str] = mapped_column(Text)
    # The text or email exactly as received. For a photo, the text the officer checked.
    original: Mapped[bytes] = mapped_column(LargeBinary)
    content_hash: Mapped[str] = mapped_column(Text)
    message_id: Mapped[str | None] = mapped_column(Text)
    received_on: Mapped[date] = mapped_column(Date)  # not the incident date
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    complaint_id: Mapped[int | None] = mapped_column(ForeignKey("complaints.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class IntakeReading(Base):
    __tablename__ = "complaint_intake_readings"
    __table_args__ = (UniqueConstraint("intake_id", "version", name="uq_complaint_intake_readings_intake_version"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    intake_id: Mapped[int] = mapped_column(ForeignKey("complaint_intakes.id", ondelete="CASCADE"))
    version: Mapped[int]
    reader: Mapped[str] = mapped_column(Text)  # pattern or model
    fields: Mapped[dict] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class IntakeCorrection(Base):
    __tablename__ = "complaint_intake_corrections"
    __table_args__ = (Index("ix_complaint_intake_corrections_intake", "intake_id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    intake_id: Mapped[int] = mapped_column(ForeignKey("complaint_intakes.id", ondelete="CASCADE"))
    field: Mapped[str] = mapped_column(Text)
    read_value: Mapped[str] = mapped_column(Text)
    corrected_value: Mapped[str] = mapped_column(Text)  # empty when the officer removed it
    corrected_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    corrected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
