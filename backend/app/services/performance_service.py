"""The performance engine behind the Driver and Conductor Performance Leaderboard (see backend/PERFORMANCE.md).

    score = max(0, min(100, base - active approved deductions)), counted from performance_events

The ledger (performance_events) is authoritative and append-only. performance_profiles.current_score is only a
projection of it: every write path recalculates it from the ledger, and rebuild_projections() can recompute all of
them. The rules are deterministic table lookups in a versioned policy; nothing here is AI or machine learning.

A deduction needs all of: a finalised decision (the L2 solution document, or the L3 decision for an escalated case),
a verified registered person who is a driver or conductor in the role the complaint was against, and an approved
action that a rule gives points for. A bus number, a date, an AI-extracted name, a Special Note, a similar name or a
past assignment is never enough. When the person is not verified the outcome is kept and the deduction waits as a
pending_attribution event until an authorised officer links a verified person (resolve_attribution).

A correction, an appeal or an overturned decision never deletes a row: sync_complaint compares what the complaint now
says with the live events and writes reversal events (negative points, referencing the original) and new events.
"""

from dataclasses import dataclass
from datetime import datetime, time
from typing import Any

from sqlalchemy import Text, and_, cast, exists, func, literal, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.core.enums import DecisionAction, DecisionOutcome, PersonType
from app.core.timezone import LOCAL
from app.models import (
    AuditLog,
    CaseDecision,
    Complaint,
    ComplaintTargetType,
    PerformanceEvent,
    PerformanceProfile,
    PerformanceScoringPolicy,
    PerformanceScoringRule,
    Person,
    Severity,
)
from app.services import audit_service
from app.services.auth_service import Principal
from app.services.complaint_intake_service import ComplaintError

ROLES = ("driver", "conductor")
BAND_ORDER = ("excellent", "good", "satisfactory", "needs_improvement", "critical")
BAND_LABEL = {
    "excellent": "Excellent",
    "good": "Good",
    "satisfactory": "Satisfactory",
    "needs_improvement": "Needs Improvement",
    "critical": "Critical",
}
COUNTED_TYPES = ("deduction", "zero_outcome", "attribution")


# ------------------------------------------------------------------ policy


def active_policy(db: Session) -> PerformanceScoringPolicy:
    policy = db.scalar(select(PerformanceScoringPolicy).where(PerformanceScoringPolicy.status == "active"))
    if policy is None:
        raise ComplaintError(500, "no_policy", "No performance scoring policy is active.")
    return policy


def policy_rules(db: Session, policy: PerformanceScoringPolicy) -> list[PerformanceScoringRule]:
    return list(
        db.scalars(
            select(PerformanceScoringRule)
            .where(PerformanceScoringRule.policy_id == policy.id)
            .order_by(PerformanceScoringRule.points.desc(), PerformanceScoringRule.id)
        )
    )


def band_of(score: int, policy: PerformanceScoringPolicy) -> str:
    limits = policy.band_limits
    if score >= limits["excellent"]:
        return "excellent"
    if score >= limits["good"]:
        return "good"
    if score >= limits["satisfactory"]:
        return "satisfactory"
    if score >= limits["needs_improvement"]:
        return "needs_improvement"
    return "critical"


def score_from_points(points: int, policy: PerformanceScoringPolicy) -> int:
    return max(0, min(100, policy.base_score - points))


def resolve_rule(
    rules: list[PerformanceScoringRule], action: DecisionAction, severity_rank: int | None
) -> PerformanceScoringRule | None:
    """The rule for an approved action. Only one applies: the most severe (most points) among those that match.

    A rule with a severity range needs the complaint's severity inside it. If no rule's range fits, the action's rules
    that name no range are used; failing that the action has no rule and costs nothing.
    """
    same_action = [r for r in rules if r.decision_action == action]

    def fits(r: PerformanceScoringRule) -> bool:
        if r.severity_rank_min is None and r.severity_rank_max is None:
            return True
        if severity_rank is None:
            return False
        return (r.severity_rank_min is None or severity_rank >= r.severity_rank_min) and (
            r.severity_rank_max is None or severity_rank <= r.severity_rank_max
        )

    matching = [r for r in same_action if fits(r)]
    if not matching:
        # No severity on the complaint: take the gentlest ranged rule of the action rather than guess a harsher one.
        ranged = [r for r in same_action if r.severity_rank_min is not None or r.severity_rank_max is not None]
        matching = sorted(ranged, key=lambda r: r.points)[:1] if severity_rank is None else []
    return max(matching, key=lambda r: (r.points, -r.id)) if matching else None


# ------------------------------------------------------------------ audit


def _audit(db: Session, actor: Principal | None, **kw: Any) -> None:
    if actor is not None:
        audit_service.record(db, actor, **kw)
        return
    db.add(
        AuditLog(
            actor_role="system", action=kw["action"], entity_type=kw["entity_type"], entity_id=kw.get("entity_id"),
            complaint_id=kw.get("complaint_id"), reason=kw.get("reason"), details=kw.get("details"),
        )
    )


# ------------------------------------------------------------------ profiles and score


def _is_rated(person: Person | None) -> bool:
    return person is not None and person.person_type in (PersonType.DRIVER, PersonType.CONDUCTOR)


def ensure_profile(db: Session, person_id: int, role: str, *, lock: bool = True) -> PerformanceProfile:
    """The person's profile, created at the base score if it does not exist, and locked for the rest of the transaction."""
    policy = active_policy(db)
    db.execute(
        pg_insert(PerformanceProfile)
        .values(person_id=person_id, role=role, current_score=policy.base_score, band=band_of(policy.base_score, policy), policy_id=policy.id)
        .on_conflict_do_nothing(constraint="uq_performance_profiles_person_role")
    )
    query = select(PerformanceProfile).where(PerformanceProfile.person_id == person_id, PerformanceProfile.role == role)
    if lock:
        query = query.with_for_update()
    return db.execute(query.execution_options(populate_existing=True)).scalar_one()


def initialize_profile(db: Session, actor: Principal | None, person_id: int) -> PerformanceProfile:
    """Give a registered driver or conductor a profile at the base score (idempotent)."""
    person = db.get(Person, person_id)
    if not _is_rated(person):
        raise ComplaintError(422, "not_rated", "Only a driver or a conductor has a performance profile.")
    existing = db.scalar(
        select(PerformanceProfile.id).where(PerformanceProfile.person_id == person_id, PerformanceProfile.role == person.person_type.value)
    )
    profile = ensure_profile(db, person_id, person.person_type.value)
    if existing is None:
        _audit(db, actor, action="performance.profile_init", entity_type="performance_profiles", entity_id=profile.id,
               details={"person_id": person_id, "role": profile.role})
    return profile


def ensure_all_profiles(db: Session) -> int:
    """A profile for every active driver and conductor (people added after the migration). Returns how many were new."""
    policy = active_policy(db)
    rows = db.execute(
        pg_insert(PerformanceProfile)
        .from_select(
            ["person_id", "role", "current_score", "band", "policy_id"],
            select(Person.id, cast(Person.person_type, Text), literal(policy.base_score), literal(band_of(policy.base_score, policy)), literal(policy.id))
            .where(Person.person_type.in_([PersonType.DRIVER, PersonType.CONDUCTOR]), Person.is_active),
        )
        .on_conflict_do_nothing(constraint="uq_performance_profiles_person_role")
        .returning(PerformanceProfile.id)
    ).all()
    return len(rows)


def _counted_points(person_id: int, role: str, policy: PerformanceScoringPolicy):
    """The sum of the points that count for a person: events on or after the policy period start, and a reversal
    follows the event it reverses (so reversing an event before the period does not subtract twice)."""
    original = aliased(PerformanceEvent)
    start = datetime.combine(policy.period_start, time(), LOCAL)
    counted = or_(
        and_(PerformanceEvent.event_type != "reversal", PerformanceEvent.effective_at >= start),
        and_(PerformanceEvent.event_type == "reversal", original.effective_at >= start),
    )
    return (
        select(func.coalesce(func.sum(PerformanceEvent.points), 0), func.count(PerformanceEvent.id), func.max(PerformanceEvent.effective_at))
        .select_from(PerformanceEvent)
        .outerjoin(original, original.id == PerformanceEvent.reversal_of_event_id)
        .where(
            PerformanceEvent.person_id == person_id,
            PerformanceEvent.role == role,
            PerformanceEvent.event_type != "pending_attribution",
            counted,
        )
    )


def calculate(db: Session, person_id: int, role: str, policy: PerformanceScoringPolicy | None = None) -> tuple[int, int, int, str, datetime | None]:
    """(score, active_points, event_count, band, last_event_at), worked out from the ledger alone."""
    policy = policy or active_policy(db)
    points, count, last = db.execute(_counted_points(person_id, role, policy)).one()
    points = max(0, int(points))
    score = score_from_points(points, policy)
    return score, points, int(count), band_of(score, policy), last


def recalculate(db: Session, profile: PerformanceProfile, policy: PerformanceScoringPolicy | None = None) -> bool:
    """Refresh the profile's projection from the ledger. Returns True when something changed."""
    policy = policy or active_policy(db)
    score, points, count, band, last = calculate(db, profile.person_id, profile.role, policy)
    changed = (profile.current_score, profile.active_points, profile.event_count, profile.band, profile.policy_id) != (score, points, count, band, policy.id)
    profile.current_score, profile.active_points, profile.event_count, profile.band = score, points, count, band
    profile.policy_id, profile.last_event_at, profile.calculated_at = policy.id, last, datetime.now(LOCAL)
    return changed


def rebuild_projections(db: Session, actor: Principal | None = None) -> dict[str, int]:
    """Recompute every profile from the ledger (also creates missing profiles). Safe to run any number of times."""
    policy = active_policy(db)
    created = ensure_all_profiles(db)
    changed = 0
    profiles = db.scalars(select(PerformanceProfile).order_by(PerformanceProfile.id).with_for_update()).all()
    for profile in profiles:
        before = (profile.current_score, profile.band)
        if recalculate(db, profile, policy):
            changed += 1
            _audit(
                db, actor, action="performance.projection_rebuild", entity_type="performance_profiles", entity_id=profile.id,
                details={"person_id": profile.person_id, "from": list(before), "to": [profile.current_score, profile.band]},
            )
    db.flush()
    return {"profiles": len(profiles), "created": created, "changed": changed}


# ------------------------------------------------------------------ the ledger


@dataclass
class Desired:
    role: str
    person_id: int | None
    event_type: str
    points: int
    rule: PerformanceScoringRule | None
    decision_id: int
    action: DecisionAction | None
    effective_at: datetime


def _live_events(db: Session, complaint_id: int) -> list[PerformanceEvent]:
    """The complaint's events that have not been reversed (or, for a pending one, attributed)."""
    reversal, attributed = aliased(PerformanceEvent), aliased(PerformanceEvent)
    return list(
        db.scalars(
            select(PerformanceEvent)
            .where(
                PerformanceEvent.complaint_id == complaint_id,
                PerformanceEvent.event_type != "reversal",
                ~exists().where(reversal.reversal_of_event_id == PerformanceEvent.id),
                ~exists().where(attributed.attributed_from_event_id == PerformanceEvent.id),
            )
            .order_by(PerformanceEvent.id)
        )
    )


def _desired(db: Session, c: Complaint, policy: PerformanceScoringPolicy, rules: list[PerformanceScoringRule]) -> Desired | None:
    """What the ledger should hold for this complaint right now, or None for nothing."""
    decision = db.scalar(select(CaseDecision).where(CaseDecision.complaint_id == c.id))
    if decision is None or c.decided_at is None:
        return None  # not final: a draft decision, or no decision, deducts nothing
    code = db.scalar(select(ComplaintTargetType.code).where(ComplaintTargetType.id == c.target_type_id))
    if code not in ROLES:
        return None  # not a complaint against a driver or a conductor
    role = code
    person = db.get(Person, c.subject_person_id) if c.subject_person_id else None
    verified = _is_rated(person) and person.person_type.value == role and person.is_active
    rank = db.scalar(select(Severity.rank).where(Severity.id == c.severity_id)) if c.severity_id else None

    if decision.outcome == DecisionOutcome.NOT_SUBSTANTIATED:
        rule, points = None, 0  # the complaint was not confirmed: recorded, but it costs nothing
    else:
        rule = resolve_rule(rules, decision.action, rank)
        points = rule.points if rule else 0
    effective = c.decided_at
    if points == 0:
        if not verified:
            return None
        return Desired(role, person.id, "zero_outcome", 0, rule, decision.id, decision.action, effective)
    if not verified:
        return Desired(role, None, "pending_attribution", points, rule, decision.id, decision.action, effective)
    return Desired(role, person.id, "deduction", points, rule, decision.id, decision.action, effective)


def _matches(e: PerformanceEvent, d: Desired, policy: PerformanceScoringPolicy) -> bool:
    return (
        e.event_type in (d.event_type, "attribution" if d.event_type == "deduction" else d.event_type)
        and e.person_id == d.person_id and e.role == d.role and e.points == d.points
        and e.rule_id == (d.rule.id if d.rule else None) and e.decision_id == d.decision_id and e.policy_id == policy.id
    )


def _add_event(db: Session, actor: Principal | None, c: Complaint, policy: PerformanceScoringPolicy, **values: Any) -> PerformanceEvent:
    event = PerformanceEvent(complaint_id=c.id, policy_id=policy.id, violation_ref=f"complaint:{c.id}", **values)
    db.add(event)
    db.flush()
    _audit(
        db, actor, action=f"performance.{event.event_type}", entity_type="performance_events", entity_id=event.id,
        complaint_id=c.id, reason=event.reason,
        details={
            "person_id": event.person_id, "role": event.role, "points": event.points, "policy_version": policy.version,
            "rule_id": event.rule_id, "reversal_of": event.reversal_of_event_id, "attributed_from": event.attributed_from_event_id,
        },
    )
    return event


def reverse_event(db: Session, actor: Principal | None, event: PerformanceEvent, policy: PerformanceScoringPolicy, reason: str) -> PerformanceEvent | None:
    """Reverse one event with a new row that references it. A second call finds the first and does nothing."""
    already = db.scalar(select(PerformanceEvent).where(PerformanceEvent.reversal_of_event_id == event.id))
    if already is not None or event.event_type == "reversal":
        return None
    c = db.get(Complaint, event.complaint_id)
    return _add_event(
        db, actor, c, policy, person_id=event.person_id, role=event.role, decision_id=event.decision_id, action=event.action,
        rule_id=event.rule_id, points=-event.points, event_type="reversal", effective_at=event.effective_at,
        reversal_of_event_id=event.id, idempotency_key=f"reversal:{event.id}", reason=reason,
        created_by_user_id=actor.id if actor is not None and actor.kind == "staff" else None,
    )


def sync_complaint(db: Session, actor: Principal | None, complaint: Complaint, *, trigger: str) -> list[PerformanceEvent]:
    """Bring the ledger in line with the complaint as it now stands. The caller holds the complaint locked and commits.

    Idempotent: if the live events already say what the complaint says, nothing is written. If they differ (the
    outcome, the action, the severity or the person changed), the old events are reversed and new ones added.
    """
    policy = active_policy(db)
    rules = policy_rules(db, policy)
    desired = _desired(db, complaint, policy, rules)
    live = _live_events(db, complaint.id)
    if desired is not None and len(live) == 1 and _matches(live[0], desired, policy):
        return []

    # Lock every profile that can change, in a fixed order, before writing.
    people = sorted({e.person_id for e in live if e.person_id} | ({desired.person_id} if desired and desired.person_id else set()))
    roles = {e.person_id: e.role for e in live if e.person_id}
    if desired and desired.person_id:
        roles[desired.person_id] = desired.role
    profiles = {pid: ensure_profile(db, pid, roles[pid]) for pid in people}

    written: list[PerformanceEvent] = []
    pending = None
    for event in live:
        if (
            desired is not None and desired.event_type == "deduction" and event.event_type == "pending_attribution"
            and event.role == desired.role and event.points == desired.points and event.decision_id == desired.decision_id
            and (event.rule_id == (desired.rule.id if desired.rule else None)) and event.policy_id == policy.id
        ):
            pending = event  # the verified person now takes over this very deduction
            continue
        reversed_ = reverse_event(db, actor, event, policy, f"{trigger}: the complaint no longer supports this event")
        if reversed_:
            written.append(reversed_)

    if desired is not None:
        n = db.scalar(select(func.count()).select_from(PerformanceEvent).where(PerformanceEvent.complaint_id == complaint.id))
        common = dict(
            person_id=desired.person_id, role=desired.role, decision_id=desired.decision_id, action=desired.action,
            rule_id=desired.rule.id if desired.rule else None, points=desired.points, effective_at=desired.effective_at,
            created_by_user_id=actor.id if actor is not None and actor.kind == "staff" else None,
        )
        if pending is not None:
            written.append(_add_event(
                db, actor, complaint, policy, event_type="attribution", attributed_from_event_id=pending.id,
                idempotency_key=f"attribution:{pending.id}", reason=f"{trigger}: a verified person is now responsible", **common,
            ))
        else:
            reason = {
                "pending_attribution": "A confirmed outcome with no verified driver or conductor: waiting for attribution",
            }.get(desired.event_type, f"{trigger}: approved outcome applied")
            written.append(_add_event(
                db, actor, complaint, policy, event_type=desired.event_type,
                idempotency_key=f"complaint:{complaint.id}:{desired.event_type}:{desired.points}:n{n}", reason=reason, **common,
            ))

    db.flush()
    if desired and desired.person_id and profiles[desired.person_id].area_id is None and complaint.area_id:
        profiles[desired.person_id].area_id = complaint.area_id
    for profile in profiles.values():
        recalculate(db, profile, policy)
    db.flush()
    return written


def resolve_attribution(db: Session, actor: Principal, complaint_id: int, person_id: int, reason: str) -> list[PerformanceEvent]:
    """An authorised officer names the verified driver or conductor for a complaint whose deduction was pending."""
    c = db.scalar(select(Complaint).where(Complaint.id == complaint_id).with_for_update())
    if c is None:
        raise ComplaintError(404, "not_found", "That complaint does not exist.")
    person = db.get(Person, person_id)
    if not _is_rated(person):
        raise ComplaintError(422, "not_rated", "Only a registered driver or conductor can be held responsible.")
    if c.subject_person_id != person_id:
        _audit(
            db, actor, action="complaint.relink", entity_type="complaints", entity_id=c.id, complaint_id=c.id,
            reason=reason, details={"from_person_id": c.subject_person_id, "to_person_id": person_id},
        )
        c.subject_person_id = person_id
        db.flush()
    return sync_complaint(db, actor, c, trigger="attribution")


def try_sync(db: Session, actor: Principal | None, complaint: Complaint, *, trigger: str) -> list[PerformanceEvent]:
    """sync_complaint for a caller that may race itself (a retry): the unique keys make the loser a no-op."""
    try:
        with db.begin_nested():
            return sync_complaint(db, actor, complaint, trigger=trigger)
    except IntegrityError:
        db.expire_all()
        return []

