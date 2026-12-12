"""Reports and export for Level 3: /api/l3/reports (Level 3 only)."""

from datetime import date

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import error, get_current_principal, require_roles
from app.api.routes import l2_cases
from app.core.enums import ComplaintStatus, RecommendationStatus, RecommendationType
from app.db.session import get_db
from app.schemas.admin_users import MAX_ID
from app.schemas.l3_reports import ReportFilters, ReportOut, ReportType
from app.schemas.statistics import FilterOptions
from app.services import l3_report_service, statistics_service
from app.services.auth_service import Principal

router = APIRouter(
    prefix="/api/l3/reports",
    tags=["l3"],
    dependencies=[Depends(require_roles("l3")), Depends(l2_cases._no_store)],
)


def report_filters(
    date_from: date | None = None,
    date_to: date | None = None,
    area_id: int | None = Query(None, ge=1, le=MAX_ID),
    category_id: int | None = Query(None, ge=1, le=MAX_ID),
    severity_id: int | None = Query(None, ge=1, le=MAX_ID),
    status: ComplaintStatus | None = None,
    recommendation_type: RecommendationType | None = None,
    recommendation_status: RecommendationStatus | None = None,
) -> ReportFilters:
    if date_from and date_to and date_from > date_to:
        raise error(422, "bad_period", "The start date must be on or before the end date.")
    return ReportFilters(
        date_from=date_from, date_to=date_to, area_id=area_id, category_id=category_id, severity_id=severity_id,
        status=status, recommendation_type=recommendation_type, recommendation_status=recommendation_status,
    )


@router.get("/options", response_model=FilterOptions)
def options(db: Session = Depends(get_db)) -> FilterOptions:
    return statistics_service.filter_options(db)


@router.get("/{report_type}", response_model=ReportOut)
def preview(report_type: ReportType, filters: ReportFilters = Depends(report_filters), db: Session = Depends(get_db)) -> ReportOut:
    return l3_report_service.preview(db, report_type, filters)


@router.get("/{report_type}/export")
def export(
    report_type: ReportType,
    filters: ReportFilters = Depends(report_filters),
    user: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> Response:
    text = l3_report_service.export_csv(db, user, report_type, filters)
    return Response(
        content="﻿" + text,  # the byte order mark lets Excel read Sinhala and Tamil text
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="sprpta-{report_type}-report.csv"'},
    )
