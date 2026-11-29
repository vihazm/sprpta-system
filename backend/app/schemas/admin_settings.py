"""Request and response shapes of the Settings screen (UC-AD-07, UI-AD-12): time targets and rating constants."""

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.admin_users import MAX_ID

Days = Field(ge=0, le=365)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TimeTargetChange(Strict):
    severity_id: int = Field(ge=1, le=MAX_ID)
    forward_days: int = Days
    decide_days: int = Days
    close_days: int = Days


class TimeTarget(TimeTargetChange):
    name: str


class TimeTargetsBody(Strict):
    targets: list[TimeTargetChange] = Field(min_length=1, max_length=10)


class WeightChange(Strict):
    severity_id: int = Field(ge=1, le=MAX_ID)
    weight: float = Field(ge=0, le=100)


class Weight(WeightChange):
    name: str


class BandLimits(Strict):
    """The lowest score of each band; below needs_improvement is Poor."""

    excellent: int = Field(ge=1, le=100)
    good: int = Field(ge=1, le=100)
    needs_improvement: int = Field(ge=1, le=100)


class RatingBody(Strict):
    """The constants of the staff rating formula (System Flow Document 5.6)."""

    weights: list[WeightChange] = Field(min_length=1, max_length=10)
    penalty_multiplier: float = Field(ge=0, le=100)
    credit_value: float = Field(ge=0, le=100)
    credit_cap: int = Field(ge=0, le=1000)
    window_months: int = Field(ge=1, le=60)
    partial_factor: float = Field(ge=0, le=1)  # how much a partly substantiated complaint counts
    band_limits: BandLimits


class Rating(BaseModel):
    weights: list[Weight]
    penalty_multiplier: float
    credit_value: float
    credit_cap: int
    window_months: int
    partial_factor: float
    band_limits: BandLimits
    formula_version: int  # raised by every saved change, and stored with each rating snapshot


class Settings(BaseModel):
    time_targets: list[TimeTarget]
    rating: Rating
