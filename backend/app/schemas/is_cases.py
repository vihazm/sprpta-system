"""Request and response shapes of the implementing (ground-level) staff portal (UI-IS-01 to UI-IS-03).

The staff see what they need to carry out the decided action and nothing about the complainant: no name, phone or
email, and not the complaint text either.
"""

from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, Field

from app.core.enums import ComplaintStatus
from app.schemas.admin_users import NoNul


class ProofFile(BaseModel):
    id: int
    file_name: str
    mime_type: str
    size_bytes: int


class DoneRecord(BaseModel):
    """Who marked the case done, when it was carried out and how."""

    done_by: str
    carried_out_on: datetime
    note: str
    proof: list[ProofFile]
    approved: bool


class IsCase(BaseModel):
    id: int
    reference_number: str
    subject: str | None
    status: ComplaintStatus
    status_label: str
    action: str  # what was decided: Warning, Fine, Suspension, Legal action or No action
    instruction: str  # what the staff must do, from the solution document
    about: str | None  # who the complaint is against: the kind and, when known, the name
    vehicle: str | None
    route_stand: str | None
    area: str | None
    can_mark_done: bool  # only while the case is waiting for implementation
    done: DoneRecord | None
    can_add_proof: bool  # the person who marked it done may add photos until the officer approves


class MarkDoneBody(BaseModel):
    note: Annotated[str, NoNul] = Field(min_length=1, max_length=1000, pattern=r"\S")
    carried_out_on: date | None = None  # the day it was carried out; today when left out
