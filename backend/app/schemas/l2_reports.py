"""Response shapes of the Level 2 area report (/api/l2/reports): the figures of a chosen period beside the same
number of days before it. They hold counts and days only, never a name or a contact."""

from datetime import date, datetime

from pydantic import BaseModel


class Count(BaseModel):
    current: int
    previous: int


class Measure(BaseModel):
    """A figure that can be empty when nothing was decided in the period."""

    current: float | None
    previous: float | None


class BreakdownRow(BaseModel):
    key: str  # a category or severity name, or the value of an outcome or action
    label: str
    current: int
    previous: int


class AreaReportOut(BaseModel):
    area: str
    date_from: date
    date_to: date
    previous_from: date
    previous_to: date
    generated_at: datetime
    received: Count  # forwarded to the area in the period, as the dashboard counts arrivals
    decided: Count  # the solution document was created in the period
    closed: Count
    escalated: Count
    overdue_now: int  # a snapshot of today, so it has no previous period
    average_decide_days: Measure  # of the cases decided in the period, as on the dashboard
    on_time_percent: Measure  # share of the cases decided in the period that met the decide-by target
    by_category: list[BreakdownRow]  # received in the period
    by_severity: list[BreakdownRow]  # received in the period
    by_outcome: list[BreakdownRow]  # of the cases decided in the period
    by_action: list[BreakdownRow]
