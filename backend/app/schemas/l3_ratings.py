"""Request and response shapes of staff ratings and their appeals for Level 3 (UC-L3-06, UC-L3-07)."""

from datetime import date, datetime

from pydantic import BaseModel, Field

from app.core.enums import AppealStatus, DecisionOutcome, PersonType, RatingBand
from app.schemas.l1_complaints import Id, Text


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
    trigger: str  # outcome_change, commendation_verified, appeal or relink
    formula_version: int


class AppealRow(BaseModel):
    id: int
    person_id: int
    person_name: str
    complaint_id: int | None
    reference_number: str | None
    severity: str | None  # of the disputed complaint
    outcome: DecisionOutcome | None  # its outcome as it stands now
    reason: str
    status: AppealStatus
    recorded_by: str
    lodged_at: datetime
    resolved_by: str | None
    resolved_at: datetime | None
    resolution: str | None
    score_before: float | None
    score_after: float | None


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
    appeals: list[AppealRow]


class AppealBody(BaseModel):
    person_id: Id
    complaint_id: Id | None = None  # the disputed complaint, if the appeal is about one
    reason: Text = Field(min_length=1, max_length=2000, pattern=r"\S")


class ResolveBody(BaseModel):
    resolution: Text = Field(min_length=1, max_length=2000, pattern=r"\S")  # what was decided and why
    outcome: DecisionOutcome | None = None  # correct the disputed complaint's outcome
    relink_to_person_id: Id | None = None  # the complaint was against someone else


class AppealPage(BaseModel):
    items: list[AppealRow]
    total: int
    open: int
