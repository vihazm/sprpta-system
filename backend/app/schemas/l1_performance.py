"""Response shapes of the Level 1 performance leaderboard (read-only): /api/l1/performance."""

from datetime import date, datetime

from pydantic import BaseModel


class PolicyOut(BaseModel):
    version: int
    name: str
    is_demonstration: bool
    period_start: date
    base_score: int
    band_limits: dict[str, int]
    review_below: int
    rules: list["RuleOut"]


class RuleOut(BaseModel):
    code: str
    label: str
    decision_action: str | None
    points: int


class AreaOut(BaseModel):
    id: int
    name: str


class OverviewOut(BaseModel):
    registered_drivers: int
    registered_conductors: int
    confirmed_violations: int
    personnel_requiring_review: int
    pending_attribution: int
    bands: dict[str, int]
    policy: PolicyOut
    needs_attention: list["LeaderboardRow"]
    areas: list[AreaOut]


class LeaderboardRow(BaseModel):
    person_id: int
    rank: int
    name: str
    registration_id: str | None
    role: str
    area: str | None
    received_complaints: int
    confirmed_violations: int
    points_deducted: int  # what is currently deducted from the official score
    score: int
    band: str
    band_label: str
    limited_history: bool


class LeaderboardPage(BaseModel):
    items: list[LeaderboardRow]
    total: int
    page: int
    page_size: int
    policy_version: int
    period_start: date
    report_start: date | None
    report_end: date | None


class ComplaintCounts(BaseModel):
    received: int
    pending: int
    confirmed: int
    dismissed: int


class ActionCount(BaseModel):
    label: str
    count: int
    points: int


class ChartPoint(BaseModel):
    at: datetime
    score: int


class PersonOut(BaseModel):
    person_id: int
    name: str
    registration_id: str | None
    role: str
    area: str | None
    score: int
    band: str
    band_label: str
    rank: int
    ranked_of: int
    last_updated: datetime | None
    active_points: int
    limited_history: bool
    counts: ComplaintCounts
    effective_actions: list[ActionCount]
    pending_attribution: int
    chart: list[ChartPoint]
    chart_available: bool
    policy: PolicyOut


class HistoryEvent(BaseModel):
    id: int
    event_type: str
    label: str
    points: int
    effective_at: datetime
    recorded_at: datetime
    complaint_id: int
    complaint_reference: str | None
    reversal_of_event_id: int | None
    status: str  # applied, reversed, reversal, pending_attribution, attributed
    reason: str | None
    policy_version: int


class HistoryPage(BaseModel):
    items: list[HistoryEvent]
    total: int
    page: int
    page_size: int


class PersonComplaint(BaseModel):
    complaint_id: int
    reference_number: str | None
    complaint_date: date | None
    registered_at: datetime | None
    status: str
    severity: str | None
    outcome: str | None
    stage: str  # received, pending, confirmed, dismissed
    points: int
    impact: str


class PersonComplaintPage(BaseModel):
    items: list[PersonComplaint]
    total: int
    page: int
    page_size: int


class ImpactOut(BaseModel):
    """What a complaint did, or is waiting to do, to a driver's or conductor's score."""

    state: str  # investigation_pending, pending_approval, dismissed, pending_attribution, applied, reversed
    label: str
    role: str
    person_id: int | None
    person_name: str | None
    points: int
    note: str
