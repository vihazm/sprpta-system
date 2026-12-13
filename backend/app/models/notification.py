from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class NotificationRead(Base):
    """Which Level 1 alerts a user has marked read.

    The alerts themselves are worked out from the complaints each time, so they cannot be duplicated; only the read marker
    is stored. The key names the alert, such as `portal_overdue:123`.
    """

    __tablename__ = "notification_reads"
    __table_args__ = (UniqueConstraint("user_id", "alert_key", name="uq_notification_reads_user_key"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    alert_key: Mapped[str] = mapped_column(Text)
    read_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
