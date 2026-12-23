"""Shapes of the bus complaint history shown to Level 1 while a complaint is entered."""

from datetime import date
from typing import Literal

from pydantic import BaseModel

Period = Literal["7d", "30d", "90d", "12m", "all"]


class StatusCount(BaseModel):
    # As Level 1 sees a case: once it has left, how Level 2 or 3 are handling it is not shown.
    status: Literal["incomplete", "forwarded", "rejected"]
    count: int


class BusHistory(BaseModel):
    """Counts only: no people, complainants or decision reasoning."""

    total: int
    by_status: list[StatusCount]
    confirmed: int  # substantiated or partly substantiated by Level 2 or 3
    unconfirmed: int  # not rejected and not confirmed
    top_category: str | None
    latest_date: date | None
    repeated_categories: list[str]
    risk: Literal["Low", "Moderate", "High"]
    risk_reason: str
