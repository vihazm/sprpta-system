"""Masked statistics and reports: /api/admin/statistics (admin only)."""

from datetime import date, datetime

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import error, require_roles
from app.core.timezone import LOCAL
from app.db.session import get_db
from app.schemas.admin_users import MAX_ID
from app.schemas.statistics import StatisticsFilters, StatisticsOut
from app.services import statistics_pdf, statistics_service

router = APIRouter(prefix="/api/admin/statistics", tags=["admin"], dependencies=[Depends(require_roles("admin"))])


def chosen(
    date_from: date | None = None,
    date_to: date | None = None,
    area_id: int | None = Query(None, ge=1, le=MAX_ID),
    category_id: int | None = Query(None, ge=1, le=MAX_ID),
    severity_id: int | None = Query(None, ge=1, le=MAX_ID),
    medium_id: int | None = Query(None, ge=1, le=MAX_ID),
) -> StatisticsFilters:
    if date_from and date_to and date_from > date_to:
        raise error(422, "bad_period", "The start date must be on or before the end date.")
    return StatisticsFilters(
        date_from=date_from,
        date_to=date_to,
        area_id=area_id,
        category_id=category_id,
        severity_id=severity_id,
        medium_id=medium_id,
    )


@router.get("", response_model=StatisticsOut)
def statistics(
    response: Response, filters: StatisticsFilters = Depends(chosen), db: Session = Depends(get_db)
) -> StatisticsOut:
    response.headers["Cache-Control"] = "no-store"
    return statistics_service.statistics(db, filters)


@router.get("/pdf")
def statistics_report(filters: StatisticsFilters = Depends(chosen), db: Session = Depends(get_db)) -> Response:
    """The same figures as a printable report."""
    content = statistics_pdf.render(statistics_service.statistics(db, filters), filters, datetime.now(LOCAL))
    name = f"sprpta-statistics-{filters.date_from or 'start'}-to-{filters.date_to or 'today'}.pdf"
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{name}"', "Cache-Control": "no-store"},
    )
