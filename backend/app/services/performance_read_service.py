"""Read side of the performance leaderboard for Level 1 (read-only). Scores are only ever read from the projection that
performance_service maintains; date filters change the reported counts, never the official score."""

from datetime import date, datetime, time, timedelta

from sqlalchemy import Select, String, and_, case, cast, exists, func, literal, select
from sqlalchemy.orm import Session, aliased

from app.core.enums import ComplaintStatus, DecisionOutcome, PersonType
from app.core.timezone import LOCAL
from app.models import (
    Area,
    CaseDecision,
    Complaint,
    ComplaintTargetType,
    PerformanceEvent,
    PerformanceProfile,
    PerformanceScoringPolicy,
    Person,
    Severity,
)
from app.schemas import l1_performance as out
from app.services import performance_service as engine
from app.services.complaint_intake_service import ComplaintError

ROUTED = (
    ComplaintStatus.FORWARDED, ComplaintStatus.UNDER_REVIEW, ComplaintStatus.AWAITING_IMPLEMENTATION,
    ComplaintStatus.DONE_AWAITING_APPROVAL, ComplaintStatus.ESCALATED, ComplaintStatus.CLOSED,
)
CONFIRMED = (DecisionOutcome.SUBSTANTIATED, DecisionOutcome.PARTLY_SUBSTANTIATED)
SORTS = ("rank", "name", "score_asc", "complaints", "violations")
MAX_PAGE = 100


def _day_start(day: date) -> datetime:
    return datetime.combine(day, time(), LOCAL)


def policy_out(db: Session, policy: PerformanceScoringPolicy) -> out.PolicyOut:
    return out.PolicyOut(
        version=policy.version, name=policy.name, is_demonstration=policy.is_demonstration, period_start=policy.period_start,
        base_score=policy.base_score, band_limits=policy.band_limits, review_below=policy.review_below,
        rules=[
            out.RuleOut(code=r.code, label=r.label, decision_action=r.decision_action.value if r.decision_action else None, points=r.points)
            for r in engine.policy_rules(db, policy)
        ],
    )


def _band_case(score, policy: PerformanceScoringPolicy):
    b = policy.band_limits
    return case(
        (score >= b["excellent"], "excellent"), (score >= b["good"], "good"), (score >= b["satisfactory"], "satisfactory"),
        (score >= b["needs_improvement"], "needs_improvement"), else_="critical",
    )


def _complaint_filters(start: date | None, end: date | None) -> list:
    conditions = [Complaint.status.in_(ROUTED), Complaint.withdrawn_at.is_(None)]
    if start:
        conditions.append(Complaint.registered_at >= _day_start(start))
    if end:
        conditions.append(Complaint.registered_at < _day_start(end + timedelta(days=1)))
    return conditions


def _confirmed_conditions() -> list:
    return [
        CaseDecision.complaint_id == Complaint.id, CaseDecision.outcome.in_(CONFIRMED), Complaint.decided_at.is_not(None),
    ]


def _population(db: Session, policy: PerformanceScoringPolicy, role: str | None, start: date | None, end: date | None) -> Select:
    """Every active driver and conductor with the official score, the rank within the role and the reported counts."""
    role_text = cast(Person.person_type, String)
    score = func.coalesce(PerformanceProfile.current_score, policy.base_score)
    base = (
        select(
            Person.id.label("person_id"),
            Person.full_name.label("name"),
            Person.staff_number.label("registration_id"),
            role_text.label("role"),
            PerformanceProfile.area_id.label("area_id"),
            score.label("score"),
            func.coalesce(PerformanceProfile.active_points, 0).label("points"),
            PerformanceProfile.calculated_at.label("updated"),
        )
        .select_from(Person)
        .outerjoin(PerformanceProfile, and_(PerformanceProfile.person_id == Person.id, PerformanceProfile.role == role_text))
        .where(Person.person_type.in_([PersonType.DRIVER, PersonType.CONDUCTOR]), Person.is_active)
    )
    if role:
        base = base.where(role_text == role)
    base = base.subquery()
    received = (
        select(func.count()).select_from(Complaint)
        .where(Complaint.subject_person_id == base.c.person_id, *_complaint_filters(start, end)).scalar_subquery()
    )
    confirmed = (
        select(func.count()).select_from(Complaint, CaseDecision)
        .where(Complaint.subject_person_id == base.c.person_id, *_complaint_filters(start, end), *_confirmed_conditions())
        .scalar_subquery()
    )
    # Rank on the official score only, within the role; equal scores share a rank.
    rank = func.rank().over(partition_by=base.c.role, order_by=base.c.score.desc())
    ranked = select(
        base, rank.label("rank"), received.label("received"), confirmed.label("confirmed"),
        _band_case(base.c.score, policy).label("band"),
    ).subquery()
    return ranked


def _row(r, area_names: dict[int, str], policy: PerformanceScoringPolicy) -> out.LeaderboardRow:
    return out.LeaderboardRow(
        person_id=r.person_id, rank=r.rank, name=r.name, registration_id=r.registration_id, role=r.role,
        area=area_names.get(r.area_id), received_complaints=r.received, confirmed_violations=r.confirmed, points_deducted=r.points, score=r.score,
        band=r.band, band_label=engine.BAND_LABEL[r.band], limited_history=r.received < policy.limited_history_below,
    )


def _areas(db: Session) -> dict[int, str]:
    return {a.id: a.name for a in db.scalars(select(Area))}


def leaderboard(
    db: Session, *, role: str, search: str, area: int | None, band: str | None, page: int, page_size: int, sort: str,
    start: date | None, end: date | None, person_ids: list[int] | None = None,
) -> out.LeaderboardPage:
    policy = engine.active_policy(db)
    pop = _population(db, policy, role, start, end)
    conditions = []
    if person_ids:  # the ranks are worked out over everyone first, so a short list still shows the true rank
        conditions.append(pop.c.person_id.in_(person_ids[:MAX_PAGE]))
    term = search.strip()
    if term:
        like = f"%{term.replace(chr(92), chr(92) * 2).replace('%', chr(92) + '%').replace('_', chr(92) + '_')}%"
        conditions.append((pop.c.name.ilike(like, escape="\\")) | (func.coalesce(pop.c.registration_id, "").ilike(like, escape="\\")))
    if area:
        conditions.append(pop.c.area_id == area)
    if band:
        conditions.append(pop.c.band == band)
    order = {
        "rank": [pop.c.rank, pop.c.name, pop.c.person_id],
        "score_asc": [pop.c.rank.desc(), pop.c.name, pop.c.person_id],
        "name": [pop.c.name, pop.c.person_id],
        "complaints": [pop.c.received.desc(), pop.c.rank, pop.c.name, pop.c.person_id],
        "violations": [pop.c.confirmed.desc(), pop.c.rank, pop.c.name, pop.c.person_id],
    }[sort]
    total = db.scalar(select(func.count()).select_from(pop).where(*conditions))
    rows = db.execute(select(pop).where(*conditions).order_by(*order).limit(page_size).offset((page - 1) * page_size)).all()
    names = _areas(db)
    return out.LeaderboardPage(
        items=[_row(r, names, policy) for r in rows], total=total, page=page, page_size=page_size,
        policy_version=policy.version, period_start=policy.period_start, report_start=start, report_end=end,
    )


def overview(db: Session, start: date | None, end: date | None) -> out.OverviewOut:
    policy = engine.active_policy(db)
    pop = _population(db, policy, None, start, end)
    drivers = db.scalar(select(func.count()).select_from(pop).where(pop.c.role == "driver"))
    conductors = db.scalar(select(func.count()).select_from(pop).where(pop.c.role == "conductor"))
    review = db.scalar(select(func.count()).select_from(pop).where(pop.c.score < policy.review_below))
    confirmed = db.scalar(select(func.coalesce(func.sum(pop.c.confirmed), 0)).select_from(pop))
    bands = dict.fromkeys(engine.BAND_ORDER, 0)
    bands.update({b: n for b, n in db.execute(select(pop.c.band, func.count()).group_by(pop.c.band)).all()})
    pending = _pending_attribution_count(db)
    worst = db.execute(
        select(pop).where(pop.c.score < policy.review_below).order_by(pop.c.score, pop.c.name, pop.c.person_id).limit(5)
    ).all()
    names = _areas(db)
    return out.OverviewOut(
        registered_drivers=drivers, registered_conductors=conductors, confirmed_violations=int(confirmed),
        personnel_requiring_review=review, pending_attribution=pending, bands=bands, policy=policy_out(db, policy),
        needs_attention=[_row(r, names, policy) for r in worst],
        areas=[out.AreaOut(id=i, name=n) for i, n in sorted(names.items(), key=lambda x: x[1])],
    )


def _pending_attribution_count(db: Session) -> int:
    attributed, reversal = aliased(PerformanceEvent), aliased(PerformanceEvent)
    return db.scalar(
        select(func.count()).select_from(PerformanceEvent).where(
            PerformanceEvent.event_type == "pending_attribution",
            ~exists().where(attributed.attributed_from_event_id == PerformanceEvent.id),
            ~exists().where(reversal.reversal_of_event_id == PerformanceEvent.id),
        )
    )


# ------------------------------------------------------------------ one person


def _person(db: Session, person_id: int) -> Person:
    person = db.get(Person, person_id)
    if person is None or person.person_type not in (PersonType.DRIVER, PersonType.CONDUCTOR):
        raise ComplaintError(404, "not_found", "That driver or conductor does not exist.")
    return person


def _counts(db: Session, person_id: int, start: date | None, end: date | None) -> out.ComplaintCounts:
    base = [Complaint.subject_person_id == person_id, *_complaint_filters(start, end)]
    decided = and_(Complaint.decided_at.is_not(None), CaseDecision.complaint_id == Complaint.id)

    def count(*extra) -> int:
        return db.scalar(select(func.count()).select_from(Complaint).outerjoin(CaseDecision, CaseDecision.complaint_id == Complaint.id).where(*base, *extra))

    outcome = CaseDecision.outcome
    return out.ComplaintCounts(
        received=count(),
        pending=count(Complaint.decided_at.is_(None)),
        confirmed=count(decided, outcome.in_(CONFIRMED)),
        dismissed=count(decided, outcome == DecisionOutcome.NOT_SUBSTANTIATED),
    )


def person_detail(db: Session, person_id: int, start: date | None, end: date | None) -> out.PersonOut:
    person = _person(db, person_id)
    policy = engine.active_policy(db)
    role = person.person_type.value
    pop = _population(db, policy, role, None, None)
    row = db.execute(select(pop).where(pop.c.person_id == person_id)).one()
    ranked_of = db.scalar(select(func.count()).select_from(pop))
    counts = _counts(db, person_id, start, end)
    all_received = _counts(db, person_id, None, None).received
    profile = db.scalar(select(PerformanceProfile).where(PerformanceProfile.person_id == person_id, PerformanceProfile.role == role))
    rules = {r.id: r for r in engine.policy_rules(db, policy)}

    events = _live_counted_events(db, person_id, role, policy)
    actions: dict[str, out.ActionCount] = {}
    for e in events:
        if e.event_type == "zero_outcome":
            continue
        label = _event_label(db, e, rules)
        entry = actions.setdefault(label, out.ActionCount(label=label, count=0, points=0))
        entry.count += 1
        entry.points += e.points
    chart = _chart(db, person_id, role, policy)
    return out.PersonOut(
        person_id=person.id, name=person.full_name, registration_id=person.staff_number, role=role,
        area=_areas(db).get(row.area_id), score=row.score, band=row.band, band_label=engine.BAND_LABEL[row.band],
        rank=row.rank, ranked_of=ranked_of, last_updated=profile.calculated_at if profile else None,
        active_points=profile.active_points if profile else 0, limited_history=all_received < policy.limited_history_below,
        counts=counts, effective_actions=sorted(actions.values(), key=lambda a: -a.points),
        pending_attribution=_pending_for(db, person_id), chart=chart, chart_available=len(chart) >= 4, policy=policy_out(db, policy),
    )


def _pending_for(db: Session, person_id: int) -> int:
    """Complaints about this person whose deduction is still waiting (for example a role that does not match)."""
    attributed, reversal = aliased(PerformanceEvent), aliased(PerformanceEvent)
    return db.scalar(
        select(func.count()).select_from(PerformanceEvent).join(Complaint, Complaint.id == PerformanceEvent.complaint_id).where(
            Complaint.subject_person_id == person_id, PerformanceEvent.event_type == "pending_attribution",
            ~exists().where(attributed.attributed_from_event_id == PerformanceEvent.id),
            ~exists().where(reversal.reversal_of_event_id == PerformanceEvent.id),
        )
    )


def _live_counted_events(db: Session, person_id: int, role: str, policy: PerformanceScoringPolicy) -> list[PerformanceEvent]:
    """The person's events that are in force: counted types, not reversed, inside the policy period."""
    reversal = aliased(PerformanceEvent)
    return list(
        db.scalars(
            select(PerformanceEvent)
            .where(
                PerformanceEvent.person_id == person_id, PerformanceEvent.role == role,
                PerformanceEvent.event_type.in_(engine.COUNTED_TYPES),
                PerformanceEvent.effective_at >= _day_start(policy.period_start),
                ~exists().where(reversal.reversal_of_event_id == PerformanceEvent.id),
            )
            .order_by(PerformanceEvent.effective_at, PerformanceEvent.id)
        )
    )


def _event_label(db: Session, e: PerformanceEvent, rules: dict) -> str:
    rule = rules.get(e.rule_id)
    if rule is None and e.rule_id is not None:
        from app.models import PerformanceScoringRule

        rule = db.get(PerformanceScoringRule, e.rule_id)
    return rule.label if rule else "Complaint not substantiated"


def _chart(db: Session, person_id: int, role: str, policy: PerformanceScoringPolicy) -> list[out.ChartPoint]:
    """The score after each counted event, oldest first, starting at the base score. Built from the ledger."""
    original = aliased(PerformanceEvent)
    start = _day_start(policy.period_start)
    rows = db.execute(
        select(PerformanceEvent.created_at, PerformanceEvent.points)
        .outerjoin(original, original.id == PerformanceEvent.reversal_of_event_id)
        .where(
            PerformanceEvent.person_id == person_id, PerformanceEvent.role == role,
            PerformanceEvent.event_type != "pending_attribution",
            ((PerformanceEvent.event_type != "reversal") & (PerformanceEvent.effective_at >= start))
            | ((PerformanceEvent.event_type == "reversal") & (original.effective_at >= start)),
        )
        .order_by(PerformanceEvent.created_at, PerformanceEvent.id)
    ).all()
    points = 0
    chart = [out.ChartPoint(at=_day_start(policy.period_start), score=policy.base_score)]
    for at, p in rows:
        points += p
        chart.append(out.ChartPoint(at=at, score=engine.score_from_points(max(0, points), policy)))
    return chart


def _status_of(db: Session, e: PerformanceEvent, reversed_ids: set[int], attributed_ids: set[int]) -> str:
    if e.event_type == "reversal":
        return "reversal"
    if e.event_type == "pending_attribution":
        return "attributed" if e.id in attributed_ids else ("reversed" if e.id in reversed_ids else "pending_attribution")
    return "reversed" if e.id in reversed_ids else "applied"


def history(db: Session, person_id: int, page: int, page_size: int) -> out.HistoryPage:
    person = _person(db, person_id)
    role = person.person_type.value
    policy_versions = {p.id: p.version for p in db.scalars(select(PerformanceScoringPolicy))}
    # The person's own events, plus the pending events (no person yet) that were later attributed to them.
    later = aliased(PerformanceEvent)
    mine = (PerformanceEvent.person_id == person_id) | exists().where(
        (later.attributed_from_event_id == PerformanceEvent.id) & (later.person_id == person_id)
    )
    query = select(PerformanceEvent, Complaint.reference_number).join(Complaint, Complaint.id == PerformanceEvent.complaint_id).where(
        PerformanceEvent.role == role, mine
    )
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(PerformanceEvent.created_at.desc(), PerformanceEvent.id.desc()).limit(page_size).offset((page - 1) * page_size)).all()
    ids = {e.id for e, _ in rows}
    reversed_ids = set(db.scalars(select(PerformanceEvent.reversal_of_event_id).where(PerformanceEvent.reversal_of_event_id.in_(ids))))
    attributed_ids = set(db.scalars(select(PerformanceEvent.attributed_from_event_id).where(PerformanceEvent.attributed_from_event_id.in_(ids))))
    rules = {}
    items = []
    for e, ref in rows:
        items.append(out.HistoryEvent(
            id=e.id, event_type=e.event_type, label=_event_label(db, e, rules) if e.event_type != "reversal" else "Reversal",
            points=e.points, effective_at=e.effective_at, recorded_at=e.created_at, complaint_id=e.complaint_id,
            complaint_reference=ref, reversal_of_event_id=e.reversal_of_event_id,
            status=_status_of(db, e, reversed_ids, attributed_ids), reason=e.reason, policy_version=policy_versions[e.policy_id],
        ))
    return out.HistoryPage(items=items, total=total, page=page, page_size=page_size)


def person_complaints(db: Session, person_id: int, page: int, page_size: int, start: date | None, end: date | None) -> out.PersonComplaintPage:
    _person(db, person_id)
    where = [Complaint.subject_person_id == person_id, *_complaint_filters(start, end)]
    base = select(Complaint, CaseDecision.outcome, Severity.name).outerjoin(CaseDecision, CaseDecision.complaint_id == Complaint.id).outerjoin(Severity, Severity.id == Complaint.severity_id).where(*where)
    total = db.scalar(select(func.count()).select_from(Complaint).where(*where))
    rows = db.execute(base.order_by(Complaint.registered_at.desc(), Complaint.id.desc()).limit(page_size).offset((page - 1) * page_size)).all()
    items = []
    for c, outcome, severity in rows:
        impact = complaint_impact(db, c)
        if c.decided_at is None:
            stage = "pending"
        else:
            stage = "confirmed" if outcome in CONFIRMED else "dismissed"
        items.append(out.PersonComplaint(
            complaint_id=c.id, reference_number=c.reference_number, complaint_date=c.complaint_date, registered_at=c.registered_at,
            status=c.status.value, severity=severity, outcome=outcome.value if outcome and c.decided_at else None, stage=stage,
            points=impact.points if impact else 0, impact=impact.label if impact else "No performance impact yet",
        ))
    return out.PersonComplaintPage(items=items, total=total, page=page, page_size=page_size)


# ------------------------------------------------------------------ a complaint's impact


def complaint_impact(db: Session, c: Complaint) -> out.ImpactOut | None:
    """The state of a complaint's performance impact, or None when it is not about a driver or conductor, or nothing
    real has happened yet (no verified person and no event). Never shows a predicted punishment."""
    code = db.scalar(select(ComplaintTargetType.code).where(ComplaintTargetType.id == c.target_type_id)) if c.target_type_id else None
    if code not in engine.ROLES or c.status not in ROUTED:
        return None
    events = list(db.scalars(select(PerformanceEvent).where(PerformanceEvent.complaint_id == c.id).order_by(PerformanceEvent.id)))
    person = db.get(Person, c.subject_person_id) if c.subject_person_id else None
    name = person.full_name if person else None
    reversed_ids = {e.reversal_of_event_id for e in events if e.reversal_of_event_id}
    attributed_ids = {e.attributed_from_event_id for e in events if e.attributed_from_event_id}
    live = [e for e in events if e.event_type != "reversal" and e.id not in reversed_ids and e.id not in attributed_ids]
    pid = person.id if person else None

    def make(state: str, label: str, points: int, note: str) -> out.ImpactOut:
        return out.ImpactOut(state=state, label=label, role=code, person_id=pid, person_name=name, points=points, note=note)

    for e in live:
        if e.event_type == "pending_attribution":
            return make("pending_attribution", "Pending attribution", 0,
                        "The outcome is confirmed, but no verified registered person is linked yet, so no points are applied.")
        if e.event_type in ("deduction", "attribution"):
            return make("applied", "Applied", e.points, "Points from the approved action are applied to the verified person's score.")
        if e.event_type == "zero_outcome":
            outcome = db.scalar(select(CaseDecision.outcome).where(CaseDecision.complaint_id == c.id))
            if outcome == DecisionOutcome.NOT_SUBSTANTIATED:
                return make("dismissed", "Dismissed", 0, "The complaint was not substantiated, so no points apply.")
            return make("dismissed", "No points applied", 0, "The approved action carries no performance deduction.")
    if any(e.event_type == "reversal" for e in events):
        return make("reversed", "Reversed", 0, "An earlier deduction was reversed after a correction or appeal. The ledger keeps both entries.")
    if c.decided_at is None and person is not None:
        if c.status == ComplaintStatus.ESCALATED:
            return make("pending_approval", "Pending approval", 0, "Waiting for the Level 3 decision. No points apply until it is approved.")
        return make("investigation_pending", "Investigation pending", 0, "No outcome yet, so no points apply.")
    return None
