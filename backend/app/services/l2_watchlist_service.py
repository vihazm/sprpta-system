"""The Level 2 repeat-offender watchlist: buses and operators (bus owners) that keep drawing complaints in the
officer's own area.

A bus or an operator is listed when it has at least REPEAT_COMPLAINTS complaints registered in the last REPEAT_MONTHS
months (both in l2_limits). Only complaints that reached the area's officer count (`in_area_id`), so another area's
complaints against the same bus are not counted: the officer cannot open them. A complaint with no matched bus (only
a typed number) or no recorded owner cannot be grouped and is left out; the page says how many there are.

The page shows counts and facts, never a verdict: these are complaints, not findings. "Substantiated" counts the
cases decided as substantiated, and the actions taken leave out "no action".
"""

import calendar
from datetime import date, datetime, time

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import DecisionAction, DecisionOutcome
from app.core.l2_limits import REPEAT_COMPLAINTS, REPEAT_MONTHS
from app.core.timezone import LOCAL
from app.models import CaseDecision, Complaint, ComplaintCategory, Person, Vehicle
from app.schemas.l2_watchlist import (
    ActionCount,
    WatchlistCase,
    WatchlistCases,
    WatchlistHint,
    WatchlistKind,
    WatchlistOut,
    WatchlistRow,
)
from app.services import l2_case_service as cases
from app.services.auth_service import Principal
from app.services.complaint_intake_service import ComplaintError

GROUP_BY = {"vehicles": Complaint.vehicle_id, "owners": Complaint.owner_person_id}


def window_start(now: datetime) -> datetime:
    """The first moment of the period: the same day REPEAT_MONTHS months ago (the last day of a shorter month)."""
    today = now.astimezone(LOCAL).date()
    year, month = divmod(today.year * 12 + today.month - 1 - REPEAT_MONTHS, 12)
    month += 1
    day = min(today.day, calendar.monthrange(year, month)[1])
    return datetime.combine(date(year, month, day), time(), LOCAL)


def _in_period(area_id: int) -> list:
    return [*cases.in_area_id(area_id), Complaint.registered_at >= window_start(datetime.now(LOCAL))]


def _groups(db: Session, area_id: int, kind: WatchlistKind, *, only: int | None = None) -> list[WatchlistRow]:
    """The buses (or owners) with enough complaints, most complaints first. `only` looks at one of them."""
    key = GROUP_BY[kind]
    conditions = [*_in_period(area_id), key.is_not(None)]
    if only is not None:
        conditions.append(key == only)
    total = func.count(Complaint.id)
    found = db.execute(
        select(
            key,
            total,
            func.count().filter(CaseDecision.outcome == DecisionOutcome.SUBSTANTIATED),
            func.max(Complaint.registered_at),
            func.count(func.distinct(Complaint.vehicle_id)),
        )
        .select_from(Complaint)
        .outerjoin(CaseDecision, CaseDecision.complaint_id == Complaint.id)
        .where(*conditions)
        .group_by(key)
        .having(total >= REPEAT_COMPLAINTS)
        .order_by(total.desc(), func.max(Complaint.registered_at).desc(), key)
    ).all()
    if not found:
        return []
    ids = [row[0] for row in found]

    categories: dict[int, tuple[int, str]] = {}  # the most common category of each, the first by name on a tie
    for group, name, n in db.execute(
        select(key, ComplaintCategory.name, func.count())
        .select_from(Complaint)
        .join(ComplaintCategory, ComplaintCategory.id == Complaint.category_id)
        .where(*_in_period(area_id), key.in_(ids))
        .group_by(key, ComplaintCategory.name)
        .order_by(key, func.count().desc(), ComplaintCategory.name)
    ).all():
        categories.setdefault(group, (n, name))

    actions: dict[int, list[ActionCount]] = {i: [] for i in ids}
    for group, action, n in db.execute(
        select(key, CaseDecision.action, func.count())
        .select_from(Complaint)
        .join(CaseDecision, CaseDecision.complaint_id == Complaint.id)
        .where(*_in_period(area_id), key.in_(ids), CaseDecision.action != DecisionAction.NO_ACTION)
        .group_by(key, CaseDecision.action)
        .order_by(key, func.count().desc(), CaseDecision.action)
    ).all():
        actions[group].append(ActionCount(action=action, count=n))

    if kind == "vehicles":
        vehicles = {v.id: v for v in db.scalars(select(Vehicle).where(Vehicle.id.in_(ids)))}
    else:
        people = dict(db.execute(select(Person.id, Person.full_name).where(Person.id.in_(ids))).all())
    return [
        WatchlistRow(
            id=group,
            name=vehicles[group].vehicle_number if kind == "vehicles" else people.get(group, "Unknown owner"),
            vehicle_type=vehicles[group].vehicle_type.value if kind == "vehicles" else None,
            buses=None if kind == "vehicles" else buses,
            complaints=n,
            substantiated=substantiated,
            latest=latest,
            top_category=categories[group][1] if group in categories else None,
            actions=actions[group],
        )
        for group, n, substantiated, latest, buses in found
    ]


def watchlist(db: Session, officer: Principal, kind: WatchlistKind) -> WatchlistOut:
    area_id = cases._area_id(officer)
    unmatched = db.scalar(
        select(func.count()).select_from(Complaint).where(*_in_period(area_id), GROUP_BY[kind].is_(None))
    )
    return WatchlistOut(
        kind=kind,
        min_complaints=REPEAT_COMPLAINTS,
        months=REPEAT_MONTHS,
        unmatched=unmatched or 0,
        items=_groups(db, area_id, kind),
    )


def cases_behind(db: Session, officer: Principal, kind: WatchlistKind, row_id: int) -> WatchlistCases:
    """The complaints behind one row, newest first. Only a bus or operator that is on the watchlist."""
    area_id = cases._area_id(officer)
    rows = _groups(db, area_id, kind, only=row_id)
    if not rows:
        raise ComplaintError(404, "not_on_watchlist", "That is not on your watchlist.")
    found = db.execute(
        select(Complaint, ComplaintCategory.name, CaseDecision, Vehicle.vehicle_number)
        .outerjoin(ComplaintCategory, ComplaintCategory.id == Complaint.category_id)
        .outerjoin(CaseDecision, CaseDecision.complaint_id == Complaint.id)
        .outerjoin(Vehicle, Vehicle.id == Complaint.vehicle_id)
        .where(*_in_period(area_id), GROUP_BY[kind] == row_id)
        .order_by(Complaint.registered_at.desc(), Complaint.id.desc())
    ).all()
    return WatchlistCases(
        name=rows[0].name,
        items=[
            WatchlistCase(
                id=c.id,
                reference_number=c.reference_number,
                subject=c.subject,
                status=c.status,
                registered_at=c.registered_at,
                category=category,
                vehicle_number=number,
                action=d.action if d else None,
                outcome=d.outcome if d else None,
            )
            for c, category, d, number in found
        ],
    )


def hint(db: Session, c: Complaint) -> WatchlistHint | None:
    """What the case page shows when the case's bus is on the watchlist; one small query, not the whole list."""
    if c.vehicle_id is None or c.area_id is None:
        return None
    rows = _groups(db, c.area_id, "vehicles", only=c.vehicle_id)
    if not rows:
        return None
    return WatchlistHint(
        vehicle_id=rows[0].id,
        vehicle_number=rows[0].name,
        complaints=rows[0].complaints,
        substantiated=rows[0].substantiated,
        months=REPEAT_MONTHS,
    )
