"""Shapes for the Level 1 forwarding check and the complaint history (read-only)."""

from typing import Any

from pydantic import BaseModel


class ForwardCheck(BaseModel):
    """What forwarding would need right now. Asking changes nothing; Forward re-checks everything itself."""

    ready: bool
    editable: bool  # only a draft or an incomplete complaint can be forwarded
    missing: list[str]  # human labels of what is still needed
    marked_duplicate: bool  # marked as a duplicate: it must be rejected, not forwarded
    pending_duplicates: list[str]  # references of close matches that still need a decision
    bus_verification: str | None  # what checking the bus against the daily records found
    has_duty_record: bool
    area: str | None
    level2_officer: str | None  # the officer it would go to; null when none is active for the area
    blockers: list[str]  # plain sentences, the same reasons Forward would refuse with


class HistoryEvent(BaseModel):
    id: int
    action: str
    occurred_at: str
    actor: str | None  # a staff member's name; a portal complainant is shown as "Complainant"
    actor_role: str
    from_status: str | None
    to_status: str | None
    reason: str | None
    details: dict[str, Any] | None


class HistoryPage(BaseModel):
    items: list[HistoryEvent]
    total: int
    page: int
    page_size: int
