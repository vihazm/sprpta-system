"""A bus's complaint history and risk level, for Level 1. Read-only.

Risk comes from confirmed violations in the last 12 months. Unconfirmed complaints can raise it to Moderate
but never to High. The numbers are read from the system_settings row "bus_risk_rules" when there is one.
"""

from collections import Counter
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import ComplaintStatus, DecisionOutcome
from app.core.timezone import LOCAL
from app.models import CaseDecision, Complaint, ComplaintCategory, Severity, SystemSetting
from app.schemas.l1_bus_history import BusHistory, Period, StatusCount

SETTING_KEY = "bus_risk_rules"
DEFAULT_RULES = {
    "points": {"Critical": 4, "High": 3, "Medium": 2, "Low": 1},
    "high_from": 6,
    "moderate_from": 2,
    "busy_count": 5,  # this many complaints in busy_days make a bus at least Moderate
    "busy_days": 90,
    "repeat_from": 2,  # this many of one category in busy_days is a repeat
}

_DAYS = {"7d": 7, "30d": 30, "90d": 90, "12m": 365, "all": None}
_RISK_DAYS = 365
_CONFIRMED = (DecisionOutcome.SUBSTANTIATED, DecisionOutcome.PARTLY_SUBSTANTIATED)


_SEEN_AS = (ComplaintStatus.INCOMPLETE, ComplaintStatus.REJECTED)  # anything else has been forwarded


def _rules(db: Session) -> dict:
    saved = db.scalar(select(SystemSetting.value).where(SystemSetting.key == SETTING_KEY))
    return {**DEFAULT_RULES, **(saved or {})}


def _risk(rows: list, rules: dict, now: datetime) -> tuple[str, str]:
    confirmed = [r for r in rows if r.outcome in _CONFIRMED and r.registered_at >= now - timedelta(days=_RISK_DAYS)]
    points = sum(rules["points"].get(r.severity, 0) for r in confirmed)
    recent = sum(
        r.status != ComplaintStatus.REJECTED and r.registered_at >= now - timedelta(days=rules["busy_days"])
        for r in rows
    )
    counted = f"{len(confirmed)} confirmed violation{'' if len(confirmed) == 1 else 's'} in 12 months ({points} points)"
    if any(r.severity_rank == 1 for r in confirmed):
        return "High", f"A confirmed Critical case. {counted}."
    if points >= rules["high_from"]:
        return "High", f"{counted}."
    if points >= rules["moderate_from"]:
        return "Moderate", f"{counted}."
    if recent >= rules["busy_count"]:
        return "Moderate", f"{recent} complaints in the last {rules['busy_days']} days. {counted}."
    return "Low", f"{counted}."


def history(db: Session, vehicle_id: int, *, period: Period, exclude_id: int | None = None) -> BusHistory:
    """The registered complaints against this bus, leaving out the one being entered."""
    query = (
        select(
            Complaint.status,
            Complaint.registered_at,
            ComplaintCategory.name.label("category"),
            Severity.name.label("severity"),
            Severity.rank.label("severity_rank"),
            CaseDecision.outcome,
        )
        .outerjoin(ComplaintCategory, ComplaintCategory.id == Complaint.category_id)
        .outerjoin(Severity, Severity.id == Complaint.severity_id)
        .outerjoin(CaseDecision, CaseDecision.complaint_id == Complaint.id)
        .where(Complaint.vehicle_id == vehicle_id, Complaint.reference_number.is_not(None))
    )
    if exclude_id is not None:
        query = query.where(Complaint.id != exclude_id)
    rows = db.execute(query).all()

    rules = _rules(db)
    now = datetime.now(LOCAL)
    days = _DAYS[period]
    shown = [r for r in rows if days is None or r.registered_at >= now - timedelta(days=days)]
    standing = [r for r in shown if r.status != ComplaintStatus.REJECTED]
    categories = Counter(r.category for r in standing if r.category)
    recent = Counter(
        r.category
        for r in rows
        if r.category
        and r.status != ComplaintStatus.REJECTED
        and r.registered_at >= now - timedelta(days=rules["busy_days"])
    )
    statuses = Counter(r.status.value if r.status in _SEEN_AS else "forwarded" for r in shown)
    confirmed = sum(r.outcome in _CONFIRMED for r in standing)
    risk, reason = _risk(rows, rules, now)

    return BusHistory(
        total=len(shown),
        by_status=[StatusCount(status=s, count=statuses[s]) for s in ("incomplete", "forwarded", "rejected") if statuses[s]],
        confirmed=confirmed,
        unconfirmed=len(standing) - confirmed,
        top_category=categories.most_common(1)[0][0] if categories else None,
        latest_date=max((r.registered_at.astimezone(LOCAL).date() for r in shown), default=None),
        repeated_categories=sorted(name for name, count in recent.items() if count >= rules["repeat_from"]),
        risk=risk,
        risk_reason=reason,
    )
