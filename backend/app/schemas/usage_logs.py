"""Response shapes of the Usage logs screen (UC-AD-05, UI-AD-10)."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

UsageEvent = Literal["login", "logout", "login_failed"]
UsageRole = Literal["l1", "l2", "l3", "admin", "implementing_staff", "portal"]


class UsageRow(BaseModel):
    id: int
    occurred_at: datetime
    who: str  # a staff member's name; a complainant's name is masked
    role: str  # for example "Level 1", "Portal" or "No account"
    event: UsageEvent
    note: str | None  # why a sign-in failed: locked, deactivated or unverified
    ip_address: str | None  # the last part is hidden


class UsagePage(BaseModel):
    items: list[UsageRow]
    total: int
    page: int
    page_size: int
    counts: dict[str, int]  # all, login, logout, login_failed: with the other filters applied
