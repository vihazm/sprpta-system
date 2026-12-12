"""Response shapes of the Level 2 watchlist (/api/l2/watchlist): buses and operators that keep drawing complaints.

These are complaints, not findings: the figures say how many complaints there were and how they were decided, and
nothing here calls anyone guilty."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.core.enums import ComplaintStatus, DecisionAction, DecisionOutcome

WatchlistKind = Literal["vehicles", "owners"]


class ActionCount(BaseModel):
    action: DecisionAction
    count: int


class WatchlistRow(BaseModel):
    id: int  # the vehicle's id, or the owner's (person) id
    name: str  # the bus number, or the owner's name
    vehicle_type: str | None  # buses only
    buses: int | None  # operators only: how many of their buses drew complaints
    complaints: int  # in the last REPEAT_MONTHS months, in this area
    substantiated: int  # of those, decided as substantiated
    latest: datetime | None  # the most recent complaint registered
    top_category: str | None  # the most common category
    actions: list[ActionCount]  # what was decided, "no action" left out


class WatchlistOut(BaseModel):
    kind: WatchlistKind
    min_complaints: int  # REPEAT_COMPLAINTS
    months: int  # REPEAT_MONTHS
    unmatched: int  # complaints in the period with no matched bus (or owner), which cannot be grouped
    items: list[WatchlistRow]


class WatchlistCase(BaseModel):
    id: int
    reference_number: str
    subject: str | None
    status: ComplaintStatus
    registered_at: datetime | None
    category: str | None
    vehicle_number: str | None
    action: DecisionAction | None
    outcome: DecisionOutcome | None


class WatchlistCases(BaseModel):
    name: str
    items: list[WatchlistCase]


class WatchlistHint(BaseModel):
    """Shown beside a case whose bus is on the watchlist."""

    vehicle_id: int
    vehicle_number: str
    complaints: int
    substantiated: int
    months: int
