"""Shapes of the Level 1 intake API (/api/l1/intake). The result of a reading is a suggestion for the officer."""

from typing import Any, Literal

from pydantic import BaseModel, Field

CORRECTABLE = (
    "severity_id",
    "subject",
    "description",
    "bus_number",
    "incident_date",
    "incident_time",
    "incident_location",
    "vehicle_type",
    "origin",
    "destination",
    "fare_amount",
    "category_id",
    "complaint_against",
    "complainant_name",
    "contact_number",
    "email",
)


class TextIntake(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    medium_id: int | None = Field(default=None, ge=1, le=2**53)  # the actual medium (SMS, letter...), not the format


class Correction(BaseModel):
    field: Literal[CORRECTABLE]  # type: ignore[valid-type]
    value: str | None = Field(default=None, max_length=5000)
    reason: str | None = Field(default=None, max_length=500)


class FeedbackBody(BaseModel):
    corrections: list[Correction] = Field(min_length=1, max_length=len(CORRECTABLE))


class CorrectionOut(BaseModel):
    value: str | None
    original: str | None
    corrected_at: str


class IntakeOut(BaseModel):
    intake_id: int
    source_type: Literal["text", "image", "email"]
    processing_status: Literal["pending", "completed", "partial", "failed"]
    detected_language: str | None
    review_required: bool = True  # always: nothing from a reading is accepted without the officer
    extraction_version: int
    extracted_data: dict[str, Any]
    missing_fields: list[str]
    conflicting_fields: list[str]
    field_sources: dict[str, str]  # the words in the source each value was read from
    confidence_scores: dict[str, Any] | None  # null: no calibrated score exists
    warnings: list[str]
    engine: str
    model_version: str
    verification_status: Literal["unverified"] = "unverified"  # official duty verification is a separate step
    original_text: str
    source_meta: dict[str, Any] | None
    corrections: dict[str, CorrectionOut]  # the officer's latest value per field; a re-analysis never overwrites these
    complaint_id: int | None


class LinkBody(BaseModel):
    complaint_id: int = Field(ge=1, le=2**53)
