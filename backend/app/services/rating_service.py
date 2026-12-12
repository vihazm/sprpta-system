"""The staff rating (System Flow Document, Staff rating): a score from 0 to 100 for every driver, conductor and
SPRPTA staff member over a rolling window of months (12 by default).

    score = 100 - multiplier x penalty + credit value x credits, limited to 0..100

The penalty adds up the severity weight of each substantiated complaint, and a partly substantiated one counts the
partial factor of it. A complaint only counts once its solution document exists (the decision is final), and a
pending one is only listed. Each verified commendation is one credit, up to the cap. The constants are the ones the
administrator sets (settings_service.rating_constants).

The score is worked out from the records whenever it is asked for, so the window moves on by itself. A snapshot is
stored when something changes it (an outcome, a verified commendation, an appeal, a re-link) and keeps the formula
version and the complaints behind that score.
"""

import calendar
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, Select, and_, case, func, select
from sqlalchemy.orm import Session

from app.core.enums import ComplaintStatus, DecisionOutcome, PersonType, RatingBand, RecommendationStatus
from app.core.timezone import LOCAL
from app.models import CaseDecision, Complaint, Person, RatingSnapshot, Recommendation, Severity
from app.services.settings_service import rating_constants

RATED = (PersonType.DRIVER, PersonType.CONDUCTOR, PersonType.SPRPTA_STAFF)
_PENDING = (ComplaintStatus.FORWARDED, ComplaintStatus.UNDER_REVIEW, ComplaintStatus.ESCALATED)


@dataclass
class Rules:
    """The constants in force today, with the window they give."""

    multiplier: int
    credit_value: int
    credit_cap: int
    partial_factor: Decimal
    band_limits: dict[str, int]
    formula_version: int
    window_months: int
    window_start: date
    window_end: date

    @property
    def since(self) -> datetime:
        return datetime.combine(self.window_start, time(), LOCAL)


@dataclass
class Score:
    person: Person
    penalty: Decimal
    credits: int
    score: Decimal
    band: RatingBand


def _months_back(day: date, months: int) -> date:
    year, month = divmod(day.year * 12 + day.month - 1 - months, 12)
    month += 1
    return date(year, month, min(day.day, calendar.monthrange(year, month)[1]))


def rules(db: Session, today: date | None = None) -> Rules:
    c = rating_constants(db)
    today = today or datetime.now(LOCAL).date()
    return Rules(
        multiplier=c["penalty_multiplier"],
        credit_value=c["credit_value"],
        credit_cap=c["credit_cap"],
        partial_factor=Decimal(str(c["partial_factor"])),
        band_limits=c["band_limits"],
        formula_version=c["formula_version"],
        window_months=c["window_months"],
        window_start=_months_back(today, c["window_months"]),
        window_end=today,
    )


def band_of(score: Decimal, r: Rules) -> RatingBand:
    limits = r.band_limits
    if score >= limits["excellent"]:
        return RatingBand.EXCELLENT
    if score >= limits["good"]:
        return RatingBand.GOOD
    if score >= limits["needs_improvement"]:
        return RatingBand.NEEDS_IMPROVEMENT
    return RatingBand.POOR


def band_condition(score: ColumnElement, band: RatingBand, r: Rules) -> ColumnElement[bool]:
    """The same bands as band_of, as a condition on the score column."""
    limits = r.band_limits
    if band == RatingBand.EXCELLENT:
        return score >= limits["excellent"]
    if band == RatingBand.GOOD:
        return and_(score >= limits["good"], score < limits["excellent"])
    if band == RatingBand.NEEDS_IMPROVEMENT:
        return and_(score >= limits["needs_improvement"], score < limits["good"])
    return score < limits["needs_improvement"]


def _counted_weight(r: Rules) -> ColumnElement:
    """What one decided complaint adds to the penalty."""
    factor = case(
        (CaseDecision.outcome == DecisionOutcome.SUBSTANTIATED, 1),
        (CaseDecision.outcome == DecisionOutcome.PARTLY_SUBSTANTIATED, r.partial_factor),
        else_=0,
    )
    return Severity.rating_weight * factor


def _decided(r: Rules) -> list:
    return [Complaint.subject_person_id.is_not(None), Complaint.decided_at >= r.since]


def scores(r: Rules) -> tuple[Select, ColumnElement]:
    """One row per rated person with the penalty, credits and score, and the score column for sorting and filtering."""
    penalties = (
        select(Complaint.subject_person_id.label("person_id"), func.sum(_counted_weight(r)).label("penalty"))
        .join(CaseDecision, CaseDecision.complaint_id == Complaint.id)
        .join(Severity, Severity.id == Complaint.severity_id)
        .where(*_decided(r))
        .group_by(Complaint.subject_person_id)
        .subquery()
    )
    credits = (
        select(Recommendation.subject_person_id.label("person_id"), func.count().label("credits"))
        .where(Recommendation.status == RecommendationStatus.COMMENDATION_VERIFIED, Recommendation.verified_at >= r.since)
        .group_by(Recommendation.subject_person_id)
        .subquery()
    )
    penalty = func.coalesce(penalties.c.penalty, 0)
    earned = func.least(func.coalesce(credits.c.credits, 0), r.credit_cap)
    score = func.greatest(0, func.least(100, 100 - r.multiplier * penalty + r.credit_value * earned))
    query = (
        select(Person, penalty.label("penalty"), earned.label("credits"), score.label("score"))
        .outerjoin(penalties, penalties.c.person_id == Person.id)
        .outerjoin(credits, credits.c.person_id == Person.id)
        .where(Person.person_type.in_(RATED), Person.is_active)
    )
    return query, score


def to_score(row, r: Rules) -> Score:
    person, penalty, credits, score = row
    return Score(person, Decimal(penalty), int(credits), Decimal(score), band_of(Decimal(score), r))


def score_of(db: Session, person_id: int, r: Rules) -> Score | None:
    """The person's score, or None for someone who is not rated (an owner, or not on record)."""
    query, _ = scores(r)
    row = db.execute(query.where(Person.id == person_id)).one_or_none()
    return to_score(row, r) if row else None


def breakdown(db: Session, person_id: int, r: Rules) -> dict[str, Any]:
    """The complaints and commendations behind the score: what counted, what is still pending."""
    decided = db.execute(
        select(Complaint, CaseDecision.outcome, Severity.name, _counted_weight(r))
        .join(CaseDecision, CaseDecision.complaint_id == Complaint.id)
        .join(Severity, Severity.id == Complaint.severity_id)
        .where(Complaint.subject_person_id == person_id, Complaint.decided_at >= r.since)
        .order_by(Complaint.decided_at.desc())
    ).all()
    pending = db.execute(
        select(Complaint, Severity.name)
        .join(Severity, Severity.id == Complaint.severity_id)
        .where(Complaint.subject_person_id == person_id, Complaint.decided_at.is_(None), Complaint.status.in_(_PENDING))
        .order_by(Complaint.registered_at)
    ).all()
    commendations = db.scalars(
        select(Recommendation)
        .where(
            Recommendation.subject_person_id == person_id,
            Recommendation.status == RecommendationStatus.COMMENDATION_VERIFIED,
            Recommendation.verified_at >= r.since,
        )
        .order_by(Recommendation.verified_at.desc())
    ).all()
    return {
        "complaints": [
            {
                "complaint_id": c.id, "reference_number": c.reference_number, "severity": severity,
                "outcome": outcome.value, "weight": float(weight), "decided_on": c.decided_at.astimezone(LOCAL).date().isoformat(),
            }
            for c, outcome, severity, weight in decided
        ],
        "pending": [
            {"complaint_id": c.id, "reference_number": c.reference_number, "severity": severity, "status": c.status.value}
            for c, severity in pending
        ],
        "commendations": [
            {"recommendation_id": x.id, "title": x.title, "verified_on": x.verified_at.astimezone(LOCAL).date().isoformat()}
            for x in commendations
        ],
    }


def record_snapshot(db: Session, person_id: int | None, trigger: str) -> RatingSnapshot | None:
    """Store the person's rating as it stands now. The caller commits it with the change that caused it.

    Nothing is stored for a complaint that names no one, or for someone who is not rated.
    """
    if person_id is None:
        return None
    r = rules(db)
    current = score_of(db, person_id, r)
    if current is None:
        return None
    snapshot = RatingSnapshot(
        person_id=person_id, window_start=r.window_start, window_end=r.window_end, penalty=current.penalty,
        credits=current.credits, score=current.score, band=current.band, formula_version=r.formula_version,
        breakdown=breakdown(db, person_id, r), trigger=trigger,
    )
    db.add(snapshot)
    db.flush()
    return snapshot
