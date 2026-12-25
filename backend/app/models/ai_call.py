from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, Identity, Index, Integer, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class AiCall(Base):
    """One request to the AI model: what it was for, how it ended and how long it took. No text is kept."""

    __tablename__ = "ai_calls"
    __table_args__ = (
        CheckConstraint("outcome IN ('ok', 'timeout', 'failed')", name="known_outcome"),
        Index("ix_ai_calls_called_at", "called_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    kind: Mapped[str] = mapped_column(Text)  # "embed" or "chat"
    outcome: Mapped[str] = mapped_column(Text)  # ok, timeout or failed
    duration_ms: Mapped[int] = mapped_column(Integer)
    called_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
