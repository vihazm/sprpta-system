from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class ComplaintIntake(Base):
    """One complaint source as it arrived (text, image or email). The original is never changed."""

    __tablename__ = "complaint_intakes"
    __table_args__ = (
        CheckConstraint("source_type IN ('text', 'image', 'email')", name="source_type_known"),
        CheckConstraint(
            "processing_status IN ('pending', 'completed', 'partial', 'failed')", name="processing_status_known"
        ),
        Index("ix_complaint_intakes_created_by", "created_by", "created_at"),
        # The same email cannot be imported twice: by its Message-ID, and by its exact content.
        Index(
            "uq_complaint_intakes_message_id",
            "source_message_id",
            unique=True,
            postgresql_where=text("source_message_id IS NOT NULL"),
        ),
        Index(
            "uq_complaint_intakes_email_hash",
            "source_hash",
            unique=True,
            postgresql_where=text("source_type = 'email'"),
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    complaint_id: Mapped[int | None] = mapped_column(ForeignKey("complaints.id"))
    source_type: Mapped[str] = mapped_column(Text)
    raw_text: Mapped[str] = mapped_column(Text)  # exactly as received, before any normalisation
    extracted_text: Mapped[str] = mapped_column(Text)  # the normalised text the analysis read
    source_hash: Mapped[str] = mapped_column(Text)  # sha256 of the raw source
    source_message_id: Mapped[str | None] = mapped_column(Text)
    source_meta: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # email headers and attachment list
    detected_language: Mapped[str | None] = mapped_column(Text)
    processing_status: Mapped[str] = mapped_column(Text, server_default="pending")
    source_file_ref: Mapped[str | None] = mapped_column(Text)
    medium_id: Mapped[int | None] = mapped_column(ForeignKey("complaint_mediums.id"))  # the actual medium, not the format
    received_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # an email's own date
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ComplaintAiExtraction(Base):
    """One reading of an intake. A re-analysis adds a new version; earlier ones stay as they were."""

    __tablename__ = "complaint_ai_extractions"
    __table_args__ = (UniqueConstraint("intake_id", "version", name="uq_complaint_ai_extractions_intake_version"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    intake_id: Mapped[int] = mapped_column(ForeignKey("complaint_intakes.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    extracted_data: Mapped[dict[str, Any]] = mapped_column(JSONB)
    confidence_scores: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # null unless a calibrated score exists
    source_references: Mapped[list[Any]] = mapped_column(JSONB)
    missing_fields: Mapped[list[Any]] = mapped_column(JSONB)
    conflicting_fields: Mapped[list[Any]] = mapped_column(JSONB)
    warnings: Mapped[list[Any]] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    engine: Mapped[str] = mapped_column(Text)  # rule-based, or the model name
    model_version: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)  # completed | partial
    processing_time_ms: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ComplaintAiFeedback(Base):
    """An officer's correction of one AI-extracted field. Kept apart from the extraction it corrects."""

    __tablename__ = "complaint_ai_feedback"
    __table_args__ = (Index("ix_complaint_ai_feedback_extraction", "extraction_id"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    extraction_id: Mapped[int] = mapped_column(ForeignKey("complaint_ai_extractions.id", ondelete="CASCADE"))
    field_name: Mapped[str] = mapped_column(Text)
    original_value: Mapped[str | None] = mapped_column(Text)
    corrected_value: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    model_version: Mapped[str] = mapped_column(Text)
    corrected_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    corrected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Corrections reach a training set only after review and anonymisation, never automatically.
    training_approved: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
