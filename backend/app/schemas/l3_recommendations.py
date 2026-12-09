"""Request and response shapes of recommendation management for Level 3 (UC-L3-03).

The list is the same page as the Level 2 register (app.schemas.l2_recommendations).
"""

from datetime import datetime

from pydantic import BaseModel

from app.core.enums import RecommendationStatus
from app.schemas.l2_recommendations import RecommendationDetail


class StatusBody(BaseModel):
    status: RecommendationStatus


class RecommendationEvent(BaseModel):
    """One line of the History panel, from the audit trail."""

    occurred_at: datetime
    actor_name: str | None  # empty for a complainant
    action: str
    from_status: RecommendationStatus | None  # only on a status change
    to_status: RecommendationStatus | None


class L3RecommendationDetail(RecommendationDetail):
    history: list[RecommendationEvent]
