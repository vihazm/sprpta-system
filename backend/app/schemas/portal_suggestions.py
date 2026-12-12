"""Request and response shapes of portal suggestions: the complainant's side and the Level 1 check."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.core.enums import RecommendationType
from app.schemas.l1_complaints import Id
from app.schemas.portal import Text


# ---------------------------------------------------------------- the complainant


class SuggestionForm(BaseModel):
    recommendation_type: RecommendationType
    title: Text = Field(min_length=1, max_length=120, pattern=r"\S")
    details: Text = Field(min_length=1, max_length=5000, pattern=r"\S")
    # who is praised, in the complainant's own words (a name, a role, a bus number); asked for a commendation only
    person_note: Text | None = Field(default=None, max_length=300)


class PortalSuggestion(BaseModel):
    """A suggestion as the complainant sees it: four simple steps, never the staff who handled it."""

    id: int
    recommendation_type: RecommendationType
    title: str
    details: str
    person_note: str | None
    submitted_at: datetime
    step: Literal[1, 2, 3, 4]
    status_label: str
    outcome: Literal["open", "closed", "not_accepted", "accepted"]
    step_dates: list[datetime | None]  # when each of the four steps was reached, if known
    can_delete: bool  # only while Level 1 has not checked it yet


# ---------------------------------------------------------------- the Level 1 check


class SuggestionToCheck(BaseModel):
    id: int
    recommendation_type: RecommendationType
    title: str
    details: str
    person_note: str | None
    complainant: str | None
    contact: str | None
    submitted_at: datetime


class AcceptBody(BaseModel):
    subject_person_id: Id | None = None  # the person commended, picked from the records; required for a commendation


class RejectSuggestionBody(BaseModel):
    reason: Text = Field(min_length=1, max_length=1000, pattern=r"\S")
