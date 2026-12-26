"""Request and response shapes of the implementing (ground-level) staff portal (UI-IS-01 to UI-IS-03).

The staff see what they need to carry out the decided action and nothing about the complainant: no name, phone or
email, and not the complaint text either.
"""

from datetime import date, datetime
from typing import Annotated, Literal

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
    approved_on: datetime | None


class CloseBy(BaseModel):
    """The case's close-by time target, while the work is still to be done."""

    at: datetime
    days_left: int  # calendar days: 0 on the day itself, negative once past
    overdue: bool
    due_soon: bool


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
    close_by: CloseBy | None  # none once the work is done
    has_document: bool  # the solution document can be downloaded
    can_mark_done: bool  # only while the case is waiting for implementation
    done: DoneRecord | None
    can_add_proof: bool  # the person who marked it done may add photos until the officer approves


HandledFilter = Literal["waiting", "closed", "no_proof"]
HandledPeriod = Literal["all", "month", "last_month", "year"]
HandledSort = Literal["newest", "oldest", "approved", "reference"]


class HandledCase(BaseModel):
    """One row of My Work. The full case opens through IsCase."""

    id: int
    reference_number: str
    subject: str | None
    status: ComplaintStatus
    status_label: str
    action: str
    vehicle: str | None
    area: str | None
    carried_out_on: datetime
    approved_on: datetime | None
    proof_files: int


class HandledCounts(BaseModel):
    all: int
    waiting: int  # done, not approved yet
    closed: int
    no_proof: int  # waiting, with no photo or receipt yet


class WorkedMonth(BaseModel):
    month: str  # "2026-12"
    cases: int


class WorkRow(BaseModel):
    """One case in the monthly work summary."""

    reference_number: str
    action: str
    vehicle: str | None
    area: str | None
    decided_on: datetime
    carried_out_on: datetime
    approved_on: datetime | None
    proof_files: int


class HandledPage(BaseModel):
    items: list[HandledCase]
    total: int
    page: int
    page_size: int
    counts: HandledCounts  # within the search, action and period chosen
    overall: HandledCounts  # everything this person handled
    this_month: int
    months: list[WorkedMonth]  # the months with work in them, the latest first


class MarkDoneBody(BaseModel):
    note: Annotated[str, NoNul] = Field(min_length=1, max_length=1000, pattern=r"\S")
    carried_out_on: date | None = None  # the day it was carried out; today when left out
