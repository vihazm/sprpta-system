"""A bus's complaint history and a risk overview, for the Level 1 officer registering a new complaint about it.

Complaints are counted as they stand; **confirmed violations** are only the cases a Level 2 or 3 decision found
substantiated (the same rule as the performance leaderboard). Everything else is an unverified complaint and is shown
apart from them. The risk level is worked out mainly from confirmed violations and their severity, with frequency only able
to raise it to Moderate; a bus is never called High, guilty or unsafe because of complaints alone. The limits are proposals
kept in system_settings (`bus_risk_rules`), not SPRPTA policy.

People appear only where the performance ledger ties a confirmed violation on this bus to a verified registered person.
No complainant details are returned.
"""

from collections import Counter
from datetime import date, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import ComplaintStatus as S
from app.core.timezone import LOCAL
from app.models import Area, CaseDecision, Complaint, ComplaintCategory, PerformanceEvent, PerformanceProfile, Person, Severity, SystemSetting, Vehicle
from app.schemas.l1_complaints import BusHistory, BusPerson, RepeatIndicator, RiskOverview
from app.services import complaint_lookup_service as lookup
from app.services import route_resolution_service as route_resolution
from app.services.performance_read_service import CONFIRMED

SETTING_KEY = "bus_risk_rules"
DEFAULT_RISK = {
    "window_months": 12,          # only confirmed violations this recent count towards the level
    "severity_points": {"Critical": 4, "High": 3, "Medium": 2, "Low": 1},
    "high_from": 6,               # weighted confirmed points
    "moderate_from": 2,
    "critical_confirmed_is_high": True,
    "frequency_days": 90,
    "frequency_moderate_from": 5,  # this many complaints in the period raise Low to Moderate, never to High
    "repeat_from": 2,              # complaints of one category within frequency_days that count as a repeat
}
PERIODS = {"7d": 7, "30d": 30, "90d": 90, "12m": 365, "all": None}
PENDING = (S.SUBMITTED, S.INCOMPLETE, S.FORWARDED)
INVESTIGATING = (S.UNDER_REVIEW, S.AWAITING_IMPLEMENTATION, S.DONE_AWAITING_APPROVAL, S.ESCALATED)


def risk_rules(db: Session) -> dict:
    row = db.get(SystemSetting, SETTING_KEY)
    saved = row.value if row is not None and isinstance(row.value, dict) else {}
    return {**DEFAULT_RISK, **{k: v for k, v in saved.items() if k in DEFAULT_RISK}}


def _stamp():
    return func.coalesce(Complaint.registered_at, Complaint.created_at)


def _registered(vehicle: Vehicle):
    return [Complaint.vehicle_id == vehicle.id, Complaint.reference_number.is_not(None)]


def risk_of(db: Session, vehicle: Vehicle, now: datetime) -> RiskOverview:
    cfg = risk_rules(db)
    since = now - timedelta(days=int(cfg["window_months"]) * 30)
    confirmed = db.execute(
        select(Severity.name, func.count())
        .select_from(Complaint)
        .join(CaseDecision, CaseDecision.complaint_id == Complaint.id)
        .join(Severity, Severity.id == Complaint.severity_id, isouter=True)
        .where(*_registered(vehicle), CaseDecision.outcome.in_(CONFIRMED), Complaint.decided_at.is_not(None), Complaint.decided_at >= since)
        .group_by(Severity.name)
    ).all()
    points = sum(cfg["severity_points"].get(name or "", 1) * n for name, n in confirmed)
    total_confirmed = sum(n for _, n in confirmed)
    recent = db.scalar(
        select(func.count()).select_from(Complaint).where(*_registered(vehicle), _stamp() >= now - timedelta(days=int(cfg["frequency_days"])))
    ) or 0
    basis: list[str] = []
    level = "low"
    if total_confirmed:
        basis.append(f"{total_confirmed} confirmed violation(s) in the last {cfg['window_months']} months (weighted {points})")
    if points >= cfg["high_from"] or (cfg["critical_confirmed_is_high"] and any(name == "Critical" for name, _ in confirmed)):
        level = "high"
    elif points >= cfg["moderate_from"]:
        level = "moderate"
    elif recent >= cfg["frequency_moderate_from"]:
        level = "moderate"
        basis.append(f"{recent} complaints in the last {cfg['frequency_days']} days (not yet confirmed)")
    if not basis:
        basis.append("no confirmed violations in the period")
    return RiskOverview(
        level=level,  # type: ignore[arg-type]
        basis=basis,
        confirmed_in_window=total_confirmed,
        note="Based mainly on confirmed violations. Complaints that are not confirmed are shown separately and are not findings.",
    )


def history(db: Session, number: str, period: str = "all") -> BusHistory:
    if period not in PERIODS:
        period = "all"
    vehicle = lookup.find_vehicle(db, number)
    if vehicle is None:
        return BusHistory(found=False, period=period)  # type: ignore[arg-type]
    now = datetime.now(LOCAL)
    where = _registered(vehicle)
    days = PERIODS[period]
    if days:
        where.append(_stamp() >= now - timedelta(days=days))
    counts = Counter(dict(db.execute(select(Complaint.status, func.count()).where(*where).group_by(Complaint.status)).all()))
    confirmed = db.scalar(
        select(func.count()).select_from(Complaint).join(CaseDecision, CaseDecision.complaint_id == Complaint.id)
        .where(*where, CaseDecision.outcome.in_(CONFIRMED), Complaint.decided_at.is_not(None))
    ) or 0
    total = sum(counts.values())
    by_category = db.execute(
        select(ComplaintCategory.name, func.count().label("n")).select_from(Complaint)
        .join(ComplaintCategory, ComplaintCategory.id == Complaint.category_id).where(*where)
        .group_by(ComplaintCategory.name).order_by(func.count().desc(), ComplaintCategory.name)
    ).all()
    latest = db.scalar(select(func.max(func.coalesce(Complaint.complaint_date, func.date(_stamp())))).where(*where))
    cfg = risk_rules(db)
    window = now - timedelta(days=int(cfg["frequency_days"]))
    repeats = db.execute(
        select(ComplaintCategory.name, func.count()).select_from(Complaint)
        .join(ComplaintCategory, ComplaintCategory.id == Complaint.category_id)
        .where(*_registered(vehicle), _stamp() >= window).group_by(ComplaintCategory.name)
        .having(func.count() >= int(cfg["repeat_from"])).order_by(func.count().desc())
    ).all()
    route = route_resolution.resolve(db, vehicle.vehicle_number)
    people = db.execute(
        select(Person.id, Person.full_name, PerformanceEvent.role, PerformanceProfile.current_score, func.count(func.distinct(PerformanceEvent.complaint_id)))
        .select_from(PerformanceEvent)
        .join(Complaint, Complaint.id == PerformanceEvent.complaint_id)
        .join(Person, Person.id == PerformanceEvent.person_id)
        .join(PerformanceProfile, (PerformanceProfile.person_id == Person.id) & (PerformanceProfile.role == PerformanceEvent.role))
        .where(*_registered(vehicle), PerformanceEvent.event_type.in_(("deduction", "attribution")))
        .group_by(Person.id, Person.full_name, PerformanceEvent.role, PerformanceProfile.current_score)
        .order_by(func.count(func.distinct(PerformanceEvent.complaint_id)).desc(), Person.full_name).limit(5)
    ).all()
    return BusHistory(
        found=True,
        period=period,  # type: ignore[arg-type]
        vehicle_number=vehicle.vehicle_number,
        route_name=route.route.route_name if route.route else None,
        district=route.area_name or db.scalar(select(Area.name).where(Area.id == vehicle.registered_area_id)),
        total=total,
        pending=sum(counts[s] for s in PENDING),
        under_investigation=sum(counts[s] for s in INVESTIGATING),
        resolved=counts[S.CLOSED],
        rejected=counts[S.REJECTED],
        confirmed_violations=confirmed,
        unverified=max(total - counts[S.REJECTED] - confirmed, 0),
        top_category=by_category[0][0] if by_category else None,
        latest_complaint=latest if isinstance(latest, date) else None,
        repeats=[RepeatIndicator(category=name, count=n, days=int(cfg["frequency_days"])) for name, n in repeats],
        risk=risk_of(db, vehicle, now),
        people=[BusPerson(person_id=i, name=n, role=r, score=s, confirmed_complaints=c) for i, n, r, s, c in people],
    )
