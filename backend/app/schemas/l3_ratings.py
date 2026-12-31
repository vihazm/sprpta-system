"""Request and response shapes of staff ratings for Level 3 (UC-L3-06)."""

from datetime import date, datetime

from pydantic import BaseModel

from app.core.enums import DecisionOutcome, PersonType, RatingBand


class RatingRow(BaseModel):
    person_id: int
    name: str
    person_type: PersonType
    penalty: float
    credits: int
    score: float
    band: RatingBand


class RatingPage(BaseModel):
    items: list[RatingRow]
    total: int
    page: int
    page_size: int


class Formula(BaseModel):
    """The constants the score was worked out with, so the screen can show the sum."""

    penalty_multiplier: int
    credit_value: int
    credit_cap: int
    window_months: int
    formula_version: int


class RatedComplaint(BaseModel):
    complaint_id: int
    reference_number: str | None
    severity: str
    outcome: DecisionOutcome
    weight: float  # what it adds to the penalty; 0 when not substantiated
    decided_on: date


class PendingComplaint(BaseModel):
    complaint_id: int
    reference_number: str | None
    severity: str
    status: str


class RatedCommendation(BaseModel):
    recommendation_id: int
    title: str
    verified_on: date


class SnapshotRow(BaseModel):
    computed_at: datetime
    score: float
    band: RatingBand
    trigger: str  # outcome_change, or commendation_verified
    formula_version: int


class PersonRating(BaseModel):
    person_id: int
    name: str
    person_type: PersonType
    staff_number: str | None
    score: float
    band: RatingBand
    penalty: float
    credits: int
    window_start: date
    window_end: date
    formula: Formula
    complaints: list[RatedComplaint]
    pending: list[PendingComplaint]
    commendations: list[RatedCommendation]
    history: list[SnapshotRow]
