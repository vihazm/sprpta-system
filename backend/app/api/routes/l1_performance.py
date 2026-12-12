"""The Level 1 performance leaderboard: /api/l1/performance (office staff, read-only).

There is deliberately no endpoint that sets a score: a score only follows from approved Level 2 / Level 3 outcomes.
"""

from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import error, require_roles
from app.db.session import get_db
from app.models import Complaint
from app.schemas.admin_users import MAX_ID, NoNul
from app.schemas.l1_performance import HistoryPage, ImpactOut, LeaderboardPage, OverviewOut, PersonComplaintPage, PersonOut
from app.services import performance_read_service as read
from app.services.complaint_intake_service import ComplaintError

def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(prefix="/api/l1/performance", tags=["l1"], dependencies=[Depends(require_roles("l1")), Depends(_no_store)])

Id = Annotated[int, Path(ge=1, le=MAX_ID)]
Size = Annotated[int, Query(ge=1, le=read.MAX_PAGE)]


def _check_dates(start: date | None, end: date | None) -> None:
    if start and end and start > end:
        raise error(422, "bad_period", "The start date is after the end date.")


@router.get("/overview", response_model=OverviewOut)
def overview(start_date: date | None = None, end_date: date | None = None, db: Session = Depends(get_db)) -> OverviewOut:
    _check_dates(start_date, end_date)
    return read.overview(db, start_date, end_date)


@router.get("/leaderboard", response_model=LeaderboardPage)
def leaderboard(
    role: Literal["driver", "conductor"] = "driver",
    search: Annotated[str, NoNul, Query(max_length=120)] = "",
    area: Annotated[int | None, Query(ge=1, le=MAX_ID)] = None,
    performance_band: Literal["excellent", "good", "satisfactory", "needs_improvement", "critical"] | None = None,
    page: Annotated[int, Query(ge=1, le=100000)] = 1,
    page_size: Size = 20,
    sort: Literal["rank", "name", "score_asc", "complaints", "violations"] = "rank",
    start_date: date | None = None,
    end_date: date | None = None,
    person_ids: Annotated[str, Query(pattern=r"^(\d{1,9})?(,\d{1,9}){0,99}$")] = "",  # the people a directory page shows
    db: Session = Depends(get_db),
) -> LeaderboardPage:
    _check_dates(start_date, end_date)
    return read.leaderboard(
        db, role=role, search=search, area=area, band=performance_band, page=page, page_size=page_size, sort=sort,
        start=start_date, end=end_date, person_ids=[int(i) for i in person_ids.split(",") if i],
    )


def _run(call):
    try:
        return call()
    except ComplaintError as exc:
        raise error(exc.status, exc.code, exc.message) from None


@router.get("/people/{person_id}", response_model=PersonOut)
def person(person_id: Id, start_date: date | None = None, end_date: date | None = None, db: Session = Depends(get_db)) -> PersonOut:
    _check_dates(start_date, end_date)
    return _run(lambda: read.person_detail(db, person_id, start_date, end_date))


@router.get("/people/{person_id}/history", response_model=HistoryPage)
def person_history(person_id: Id, page: Annotated[int, Query(ge=1, le=100000)] = 1, page_size: Size = 20, db: Session = Depends(get_db)) -> HistoryPage:
    return _run(lambda: read.history(db, person_id, page, page_size))


@router.get("/people/{person_id}/complaints", response_model=PersonComplaintPage)
def person_complaints(
    person_id: Id, page: Annotated[int, Query(ge=1, le=100000)] = 1, page_size: Size = 20,
    start_date: date | None = None, end_date: date | None = None, db: Session = Depends(get_db),
) -> PersonComplaintPage:
    _check_dates(start_date, end_date)
    return _run(lambda: read.person_complaints(db, person_id, page, page_size, start_date, end_date))


@router.get("/complaints/{complaint_id}/impact", response_model=ImpactOut | None)
def complaint_impact(complaint_id: Id, db: Session = Depends(get_db)) -> ImpactOut | None:
    """The 'Performance Impact' of one complaint; null until a verified person or a ledger event exists."""
    c = db.scalar(select(Complaint).where(Complaint.id == complaint_id))
    if c is None:
        raise error(404, "not_found", "That complaint does not exist.")
    return read.complaint_impact(db, c)
