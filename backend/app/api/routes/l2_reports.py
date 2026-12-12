"""The Level 2 area report: /api/l2/reports, with /pdf and /csv downloads (area officers only, own area only)."""

from datetime import date

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import error, get_current_principal, require_roles
from app.api.routes import l2_cases
from app.db.session import get_db
from app.schemas.l2_reports import AreaReportOut
from app.services import l2_report_service
from app.services.auth_service import Principal
from app.services.complaint_intake_service import ComplaintError

router = APIRouter(
    prefix="/api/l2/reports",
    tags=["l2"],
    dependencies=[Depends(require_roles("l2")), Depends(l2_cases._no_store)],
)


def period(date_from: date = Query(), date_to: date = Query()) -> tuple[date, date]:
    return date_from, date_to


@router.get("", response_model=AreaReportOut)
def area_report(
    dates: tuple[date, date] = Depends(period),
    officer: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> AreaReportOut:
    try:
        return l2_report_service.report(db, officer, *dates)
    except ComplaintError as exc:
        raise error(exc.status, exc.code, exc.message) from None


@router.get("/pdf")
def download_pdf(
    dates: tuple[date, date] = Depends(period),
    officer: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> Response:
    try:
        content = l2_report_service.export_pdf(db, officer, *dates)
    except ComplaintError as exc:
        raise error(exc.status, exc.code, exc.message) from None
    return Response(
        content=content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="sprpta-area-report-{dates[0]}-to-{dates[1]}.pdf"'},
    )


@router.get("/csv")
def download_csv(
    dates: tuple[date, date] = Depends(period),
    officer: Principal = Depends(get_current_principal),
    db: Session = Depends(get_db),
) -> Response:
    try:
        text = l2_report_service.export_csv(db, officer, *dates)
    except ComplaintError as exc:
        raise error(exc.status, exc.code, exc.message) from None
    return Response(
        content="﻿" + text,  # the byte order mark lets Excel read Sinhala and Tamil text
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="sprpta-area-report-{dates[0]}-to-{dates[1]}.csv"'},
    )
