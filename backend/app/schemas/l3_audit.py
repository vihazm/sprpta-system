"""Response shapes of the audit trail viewer for Level 3 (UC-L3-05). Read-only: there is nothing to send."""

from datetime import datetime

from pydantic import BaseModel

from app.schemas.statistics import Option


class AuditEntry(BaseModel):
    id: int
    occurred_at: datetime
    actor_name: str | None  # empty for a complainant or the system
    actor_role: str
    action: str
    entity_type: str
    entity_id: int | None
    complaint_id: int | None
    reference_number: str | None
    openable: bool  # Level 3 opens only the cases escalated to it
    from_status: str | None
    to_status: str | None
    reason: str | None


class AuditPage(BaseModel):
    items: list[AuditEntry]
    total: int
    page: int
    page_size: int
    users: list[Option]  # the staff who appear in the trail, for the user filter
    actions: list[str]  # the actions that appear in the trail, for the action filter
