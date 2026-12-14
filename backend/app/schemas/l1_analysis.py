"""Shapes of the Level 1 complaint analysis API (/api/l1/analysis).

The analysis is a suggestion for the officer to check. It never saves, forwards or rejects anything.
"""

from typing import Literal

from pydantic import BaseModel, Field

Language = Literal["English", "Sinhala", "Tamil", "Mixed", "Unknown"]
FieldName = Literal[
    "bus_number", "incident_date", "incident_time", "mobile", "email", "fare", "location", "category", "subject"
]


class TextBody(BaseModel):
    text: str = Field(min_length=1, max_length=20000)


class Evidence(BaseModel):
    """Where in the source a value was read from, so the officer can find it."""

    field: FieldName
    quote: str
    start: int
    end: int


class Suggestion(BaseModel):
    value: str
    category_id: int | None = None
    basis: list[str] = []  # the words in the text that led to the suggestion


class Extracted(BaseModel):
    bus_number: str | None = None
    incident_date: str | None = None  # yyyy-mm-dd
    incident_time: str | None = None  # HH:MM
    mobile: str | None = None
    email: str | None = None
    fare: str | None = None
    subject: str | None = None


class Analysis(BaseModel):
    """What was read from one source. There is no confidence number: this engine does not produce a calibrated one."""

    engine: str  # how it was produced; "rule-based" means patterns and word lists, not a trained model
    status: Literal["completed", "partial"]
    language: Language
    summary: str
    extracted: Extracted
    category: Suggestion | None = None
    missing: list[str] = []
    conflicts: list[str] = []
    evidence: list[Evidence] = []
    text: str  # the text that was analysed (for an image, the OCR text the officer can correct)


class EmailAttachment(BaseModel):
    name: str
    content_type: str
    size: int


class EmailAnalysis(BaseModel):
    sender: str | None
    subject: str | None
    received: str | None  # the Date header as sent; it is not the incident date
    message_id: str | None
    attachments: list[EmailAttachment]
    body: str
    analysis: Analysis


class VoiceAnalysis(BaseModel):
    file_name: str
    size: int
    duration_seconds: float | None
    language: str | None  # as recognised: si, ta, en, ...
    transcript: str  # to be checked by the officer, never trusted
    warnings: list[str] = []
    analysis: Analysis


class ImageAnalysis(BaseModel):
    file_name: str
    size: int
    warnings: list[str] = []
    analysis: Analysis
