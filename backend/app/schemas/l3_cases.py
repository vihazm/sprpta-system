"""Request and response shapes of the Level 3 dashboard and escalated cases (UC-L3-01, UC-L3-02).

One case opens with the same CaseDetail as at Level 2 (app.schemas.l2_cases).
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas.l2_cases import CaseRow, RecommendationRow

# Waiting: Escalated, not decided yet. Decided: Level 3 created the solution document. Overdue is a flag.
L3View = Literal["waiting", "decided", "overdue"]


class L3CaseRow(CaseRow):
    area: str | None
    escalated_at: datetime | None
    escalated_by: str | None
    reason: str | None
    openable: bool  # Level 3 opens only the cases escalated to it, not the other cases listed as overdue


class L3CasePage(BaseModel):
    items: list[L3CaseRow]
    total: int
    page: int
    page_size: int
    counts: dict[str, int]  # waiting, decided, overdue and all, matching the search and the severity


class MonthFigures(BaseModel):
    received: int
    closed: int
    overdue: int  # open cases past a time target now, not only this month's


class ActivityEntry(BaseModel):
    occurred_at: datetime
    actor_name: str | None
    actor_role: str
    action: str
    reference_number: str | None
    to_status: str | None


class RecommendationSummary(BaseModel):
    counts: dict[str, int]  # per status, plus "all"
    latest: list[RecommendationRow]


class L3DashboardOut(BaseModel):
    counts: dict[str, int]  # registered cases per status, plus "all" and "overdue"
    month: MonthFigures
    escalated: list[L3CaseRow]  # the most urgent cases waiting for Level 3
    overdue: list[L3CaseRow]  # the most overdue cases anywhere in the system
    overdue_at_level2: int
    recommendations: RecommendationSummary
    activity: list[ActivityEntry]
