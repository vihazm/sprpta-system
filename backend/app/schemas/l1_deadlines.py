"""The Level 1 deadline card: cases still with Level 1 that are late, due today or waiting."""

from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.core.enums import ComplaintStatus


class DeadlineCase(BaseModel):
    id: int
    reference_number: str | None
    subject: str | None
    status: ComplaintStatus
    state: Literal["late", "due_today", "waiting"]
    due_date: date | None  # none while the clock is paused


class Deadlines(BaseModel):
    late: int
    due_today: int
    waiting: int
    cases: list[DeadlineCase]  # the most urgent ones
