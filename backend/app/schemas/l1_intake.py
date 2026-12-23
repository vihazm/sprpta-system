"""Shapes of the complaint reader."""

from datetime import date, datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from app.schemas.admin_users import MAX_ID, NoNul

MAX_TEXT = 20_000

SourceType = Literal["text", "email", "photo"]


class TextIn(BaseModel):
    text: Annotated[str, NoNul] = Field(min_length=1, max_length=MAX_TEXT, pattern=r"\S")
    # "photo" sends the text read from the picture, after the officer has checked it.
    source: Literal["text", "photo"] = "text"


class LinkIn(BaseModel):
    complaint_id: int = Field(ge=1, le=MAX_ID)


class Capabilities(BaseModel):
    photo_languages: list[str]  # empty when photo reading is not set up
    model: bool


class TextOut(BaseModel):
    text: str


class IntakeSummary(BaseModel):
    id: int
    source_type: SourceType
    preview: str
    created_at: datetime


class IntakeOut(BaseModel):
    id: int
    source_type: SourceType
    received_on: date
    original_text: str
    attachment_names: list[str]  # listed only, never read
    version: int
    reader: Literal["pattern", "model"]
    fields: dict[str, str | int]
