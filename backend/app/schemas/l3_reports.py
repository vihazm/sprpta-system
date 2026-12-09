"""Request and response shapes of the Level 3 reports (UC-L3-04, F-32).

The client has not defined the report types or the export formats ([OPEN] in the UI Flow Document), so there are
three plain reports and a CSV export, which a spreadsheet opens.
"""

from datetime import date
from typing import Literal

from pydantic import BaseModel

from app.core.enums import ComplaintStatus, RecommendationStatus, RecommendationType

ReportType = Literal["cases", "decisions", "recommendations"]


class ReportFilters(BaseModel):
    """A report uses the filters that make sense for it and ignores the rest."""

    date_from: date | None = None
    date_to: date | None = None
    area_id: int | None = None
    category_id: int | None = None
    severity_id: int | None = None
    status: ComplaintStatus | None = None  # cases
    recommendation_type: RecommendationType | None = None
    recommendation_status: RecommendationStatus | None = None


class ReportOut(BaseModel):
    type: ReportType
    title: str
    columns: list[str]
    rows: list[list[str]]  # the first rows only: the export has them all
    total: int
