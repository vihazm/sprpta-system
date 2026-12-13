"""One place that answers: for this bus on this day, which route is it registered on, and which district is responsible.

Bus registration number -> registered bus -> its route (the permit's route, plus any dated route authorization) ->
the district the route belongs to (routes_stands.area_id) -> the active Level 2 officer of that district.

Used by manual registration, the AI readers (text, email, image), editing and the final forward, so they cannot
disagree. Nothing here guesses: the number's prefix is never read, route names are never matched to districts, and a
route without a district stays without one.
"""

import re
from datetime import date, datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.roles import UserRole
from app.core.timezone import LOCAL
from app.models import Area, Permit, RouteAuthorization, RouteStand, User, Vehicle
from app.schemas.l1_complaints import RouteCandidate, RouteResolution
from app.services import complaint_lookup_service as lookup

_PLATE = re.compile(r"^[A-Z0-9]{3,14}$")
# The workbook keeps the route number inside the name: "297 Elpitiya - Galle" or "Galle - Matara (route 2)".
_NUMBER = re.compile(r"^\s*(\d+(?:/\d+)?)\s|\(route\s+([\w/]+)\)", re.I)


def normalize_number(raw: str | None) -> str:
    return "".join((raw or "").split()).replace("-", "").upper()


def route_number_of(name: str) -> str | None:
    m = _NUMBER.search(name)
    return (m.group(1) or m.group(2)) if m else None


def _candidate(route: RouteStand, area_name: str | None, source: str) -> RouteCandidate:
    return RouteCandidate(
        route_stand_id=route.id,
        route_number=route_number_of(route.name),
        route_name=route.name,
        area_id=route.area_id,
        area_name=area_name,
        source=source,  # type: ignore[arg-type]
    )


def route_candidates(db: Session, vehicle: Vehicle, on: date) -> list[RouteCandidate]:
    """The verified routes of a vehicle: its active permits' routes and the authorizations valid on that day."""
    rows: list[tuple[RouteStand, str | None, str]] = []
    permit_routes = db.execute(
        select(RouteStand, Area.name)
        .join(Permit, Permit.route_stand_id == RouteStand.id)
        .join(Area, Area.id == RouteStand.area_id, isouter=True)
        .where(Permit.vehicle_id == vehicle.id, Permit.is_active, RouteStand.is_active)
        .order_by(Permit.id)
    ).all()
    rows += [(r, a, "permit") for r, a in permit_routes]
    authorized = db.execute(
        select(RouteStand, Area.name)
        .join(RouteAuthorization, RouteAuthorization.route_stand_id == RouteStand.id)
        .join(Area, Area.id == RouteStand.area_id, isouter=True)
        .where(
            RouteAuthorization.vehicle_id == vehicle.id,
            RouteAuthorization.valid_from <= on,
            or_(RouteAuthorization.valid_to.is_(None), RouteAuthorization.valid_to >= on),
            RouteStand.is_active,
        )
        .order_by(RouteAuthorization.id)
    ).all()
    rows += [(r, a, "authorization") for r, a in authorized]
    seen: set[int] = set()
    found = []
    for route, area_name, source in rows:
        if route.id not in seen:
            seen.add(route.id)
            found.append(_candidate(route, area_name, source))
    return found


def district_officer(db: Session, area_id: int | None) -> User | None:
    """The Level 2 officer who receives a district's complaints: the first active one, by id, when there are several."""
    if area_id is None:
        return None
    return db.scalar(
        select(User).where(User.role == UserRole.L2, User.is_active, User.area_id == area_id).order_by(User.id)
    )


def _result(status: str, message: str, **more) -> RouteResolution:
    return RouteResolution(status=status, message=message, **more)  # type: ignore[arg-type]


def resolve(
    db: Session, number: str | None, incident_date: date | None = None, route_stand_id: int | None = None
) -> RouteResolution:
    """Look a bus up and say which route and district apply. Reads only."""
    wanted = normalize_number(number)
    if not wanted or not _PLATE.match(wanted):
        return _result("invalid_number", "Enter a valid bus registration number, for example ND-7782.")
    vehicle = lookup.find_vehicle(db, wanted)
    if vehicle is None:
        return _result(
            "vehicle_not_found",
            "No registered bus has this number. Check it, or choose the responsible district yourself.",
        )
    on = incident_date or datetime.now(LOCAL).date()
    candidates = route_candidates(db, vehicle, on)
    base = {"vehicle_id": vehicle.id, "vehicle_number": vehicle.vehicle_number, "candidates": candidates}
    if not candidates:
        return _result("no_route", "This bus has no registered route. The bus's registered district is used.", **base)
    chosen = next((c for c in candidates if c.route_stand_id == route_stand_id), None)
    if chosen is None and len(candidates) == 1:
        chosen = candidates[0]
    if chosen is None:
        areas = {c.area_id for c in candidates}
        common = next(iter(areas)) if len(areas) == 1 and None not in areas else None
        area_name = next((c.area_name for c in candidates), None) if common else None
        officer = district_officer(db, common)
        return _result(
            "multiple_routes",
            "This bus is registered on more than one route. Choose the route for this incident.",
            area_id=common,
            area_name=area_name,
            officer_name=officer.full_name if officer else None,
            **base,
        )
    if chosen.area_id is None:
        return _result(
            "no_district",
            f"Route {chosen.route_name} has no responsible district. The bus's registered district is used.",
            route=chosen,
            **base,
        )
    officer = district_officer(db, chosen.area_id)
    message = (
        f"Verified: {chosen.route_name}, {chosen.area_name}."
        if officer
        else f"Verified: {chosen.route_name}, {chosen.area_name}. No Level 2 officer is assigned to this district yet."
    )
    return _result(
        "ok",
        message,
        route=chosen,
        area_id=chosen.area_id,
        area_name=chosen.area_name,
        officer_name=officer.full_name if officer else None,
        **base,
    )


def verified_area(db: Session, resolution: RouteResolution, vehicle: Vehicle) -> int:
    """The district to use: the route's, or the bus's registered one when the route gives none."""
    return resolution.area_id if resolution.area_id is not None else vehicle.registered_area_id
