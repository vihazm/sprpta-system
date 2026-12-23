"""What Level 1 reads about one complaint: what was entered and the statuses it has reached."""

from datetime import datetime

from pydantic import BaseModel


class Detail(BaseModel):
    label: str
    value: str


class TimelineStep(BaseModel):
    status: str
    at: datetime


class ComplaintView(BaseModel):
    """Nothing from the Level 2 or Level 3 review belongs here: no reasoning, decision, outcome or AI output."""

    id: int
    reference_number: str | None
    status: str
    editable: bool  # still with Level 1, so it can be opened in the form
    details: list[Detail]
    description: str | None
    attachments: list[str]
    timeline: list[TimelineStep]
