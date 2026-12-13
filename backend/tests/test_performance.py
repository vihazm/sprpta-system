"""The performance leaderboard: the event ledger, the scoring policy, the Level 2 / Level 3 integration and the
read-only Level 1 API. Scores come from the real decision flow wherever a test is about behaviour."""

import threading
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.core.enums import ComplaintStatus, DecisionAction, DecisionOutcome, PersonType
from app.core.roles import UserRole
from app.core.timezone import LOCAL
from app.db.session import SessionLocal
from app.models import (
    AuditLog,
    CaseDecision,
    Complaint,
    PerformanceEvent,
    PerformanceProfile,
    PerformanceScoringPolicy,
    PerformanceScoringRule,
    Person,
    Severity,
)
from app.services import performance_service as engine
from app.services.auth_service import Principal
from tests.conftest import make_user, sign_in, target_id
from tests.test_l2_cases import area, forwarded  # noqa: F401  (area is a fixture)
from tests.test_l3_cases import DOCUMENT, as_chairman, decision_body, escalate, sign_in_as

L2 = "/api/l2/cases"
L3 = "/api/l3/cases"
API = "/api/l1/performance"


@pytest.fixture
def s(db, area):
    """The L2 setup plus the Medium and High severities, a chairman and the Level 1 clerk's login."""
    _SESSIONS[:] = [db]
    area.mid = Severity(name="Medium", rank=3, forward_days=2, decide_days=7, rating_weight=2, close_days=14)
    area.high = Severity(name="High", rank=2, forward_days=1, decide_days=3, close_days=7, rating_weight=4)
    db.add_all([area.mid, area.high])
    area.chairman = make_user(db, "chairman@sprpta.test", UserRole.L3, full_name="Chairman Silva")
    db.commit()
    return area


def person(db, name="Kasun Bandara", kind=PersonType.DRIVER, number=None) -> Person:
    p = Person(full_name=name, person_type=kind, staff_number=number)
    db.add(p)
    db.commit()
    return p


def case(db, s, who=None, *, severity=None, target="driver", **changes) -> Complaint:
    return forwarded(
        db, s, severity=severity or s.low, subject_person_id=who.id if who else None, target_type_id=target_id(db, target), **changes
    )


def db_session_refresh():
    """The API worked in its own session: let the test session read the committed rows again."""
    _SESSIONS[0].expire_all()


_SESSIONS: list = []


def finalize(client, c, *, action="suspension", outcome="substantiated"):
    """The area officer (signed in) records the decision and creates the solution document: the decision is final."""
    r = client.put(f"{L2}/{c.id}/decision", json={"action": action, "outcome": outcome, "reasoning": "Secret reasoning."})
    assert r.status_code == 200, r.text
    r = client.post(f"{L2}/{c.id}/solution-document", json=DOCUMENT)
    assert r.status_code == 201, r.text
    db_session_refresh()


def events(db, who=None, c=None):
    db.expire_all()
    q = select(PerformanceEvent).order_by(PerformanceEvent.id)
    if who is not None:
        q = q.where(PerformanceEvent.person_id == who.id)
    if c is not None:
        q = q.where(PerformanceEvent.complaint_id == c.id)
    return list(db.scalars(q))


def profile(db, who) -> PerformanceProfile:
    db.expire_all()
    return db.scalar(select(PerformanceProfile).where(PerformanceProfile.person_id == who.id))


def officer_principal(s) -> Principal:
    return Principal(kind="staff", id=s.officer.id, role="l2", name=s.officer.full_name, area_id=s.galle.id, session_id=0)


def as_l1(client):
    sign_in_as(client, "office@sprpta.test")


# ---------------------------------------------------------------- profiles and the policy


def test_01_a_registered_driver_or_conductor_starts_at_100(db, s):
    driver, conductor = person(db), person(db, "Nuwan", PersonType.CONDUCTOR)
    engine.ensure_all_profiles(db)
    db.commit()
    assert (profile(db, driver).current_score, profile(db, driver).band) == (100, "excellent")
    assert (profile(db, conductor).role, profile(db, conductor).current_score) == ("conductor", 100)


def test_02_initialising_a_profile_is_idempotent_and_only_for_drivers_and_conductors(db, s):
    driver, owner = person(db), person(db, "Owner", PersonType.OWNER)
    engine.initialize_profile(db, officer_principal(s), driver.id)
    engine.initialize_profile(db, officer_principal(s), driver.id)
    db.commit()
    assert db.query(PerformanceProfile).filter_by(person_id=driver.id).count() == 1
    with pytest.raises(Exception) as e:
        engine.initialize_profile(db, officer_principal(s), owner.id)
    assert e.value.code == "not_rated"
    db.rollback()
    assert db.query(AuditLog).filter_by(action="performance.profile_init").count() == 1


def test_03_the_bands_follow_the_policy_limits(db, s):
    policy = engine.active_policy(db)
    assert policy.is_demonstration and policy.period_start.isoformat() == "2026-01-01" and policy.base_score == 100
    expected = {100: "excellent", 90: "excellent", 89: "good", 75: "good", 74: "satisfactory", 60: "satisfactory",
                59: "needs_improvement", 40: "needs_improvement", 39: "critical", 0: "critical"}
    assert {score: engine.band_of(score, policy) for score in expected} == expected


def test_04_every_level_two_action_maps_to_one_demonstration_rule(db, s):
    policy = engine.active_policy(db)
    rules = engine.policy_rules(db, policy)

    def points(action, rank):
        rule = engine.resolve_rule(rules, action, rank)
        return rule.code, rule.points

    assert points(DecisionAction.WARNING, 4) == ("verbal_warning", 2)      # Low
    assert points(DecisionAction.WARNING, 3) == ("written_warning", 5)     # Medium
    assert points(DecisionAction.WARNING, 2) == ("formal_notice", 8)       # High
    assert points(DecisionAction.WARNING, 1) == ("formal_notice", 8)       # Critical
    assert points(DecisionAction.FINE, 3) == ("fine", 10)
    assert points(DecisionAction.SUSPENSION, 2) == ("suspension", 20)
    assert points(DecisionAction.LEGAL_ACTION, 1) == ("licence_action", 30)
    assert points(DecisionAction.NO_ACTION, 3) == ("no_action", 0)
    assert points(DecisionAction.WARNING, None) == ("verbal_warning", 2)   # unknown severity: the gentlest rule


# ---------------------------------------------------------------- deductions through the real flow


def test_05_an_approved_action_against_a_verified_driver_deducts_through_the_real_flow(client, db, s):
    driver = person(db)
    c = case(db, s, driver, severity=s.high)
    finalize(client, c, action="suspension")
    (e,) = events(db, driver)
    assert (e.event_type, e.points, e.role, e.complaint_id, e.violation_ref) == ("deduction", 20, "driver", c.id, f"complaint:{c.id}")
    assert (e.policy_id, e.rule_id is not None, e.decision_id is not None) == (engine.active_policy(db).id, True, True)
    p = profile(db, driver)
    assert (p.current_score, p.band, p.active_points) == (80, "good", 20)


def test_06_a_draft_decision_or_an_open_case_deducts_nothing(client, db, s):
    driver = person(db)
    c = case(db, s, driver)
    assert client.put(f"{L2}/{c.id}/decision", json={"action": "fine", "outcome": "substantiated", "reasoning": "x"}).status_code == 200
    assert events(db, driver) == []  # decided in draft only: no solution document yet
    assert profile(db, driver) is None or profile(db, driver).current_score == 100


def test_07_a_dismissed_complaint_is_recorded_with_zero_points(client, db, s):
    driver = person(db)
    c = case(db, s, driver)
    finalize(client, c, action="no_action", outcome="not_substantiated")
    (e,) = events(db, driver)
    assert (e.event_type, e.points) == ("zero_outcome", 0)
    assert profile(db, driver).current_score == 100


def test_08_an_unverified_person_keeps_the_outcome_but_the_deduction_waits_for_attribution(client, db, s):
    c = case(db, s, None, subject_person_text="Kasun Bandara", severity=s.high)  # only a name as written
    finalize(client, c, action="suspension")
    (e,) = events(db)
    assert (e.event_type, e.person_id, e.points) == ("pending_attribution", None, 20)
    db.expire_all()
    assert db.scalar(select(CaseDecision.outcome).where(CaseDecision.complaint_id == c.id)) == DecisionOutcome.SUBSTANTIATED


def test_09_a_similar_name_a_bus_number_or_typed_text_never_deducts(client, db, s):
    twin = person(db, "Kasun Bandara")
    c = case(db, s, None, subject_person_text="Kasun Bandara", vehicle_number_entered="SP NB-2345")
    finalize(client, c, action="fine")
    assert events(db, twin) == []  # the same name as a registered driver is not an identification
    assert [e.event_type for e in events(db)] == ["pending_attribution"]
    assert not db.query(PerformanceProfile).filter_by(person_id=twin.id).filter(PerformanceProfile.active_points > 0).count()


def test_10_an_authorised_officer_resolves_attribution_without_double_counting(client, db, s):
    driver = person(db)
    c = case(db, s, None, subject_person_text="Kasun", severity=s.high)
    finalize(client, c, action="suspension")
    pending = events(db)[0]
    engine.resolve_attribution(db, officer_principal(s), c.id, driver.id, "Confirmed from the licence")
    db.commit()
    kinds = [(e.event_type, e.person_id, e.points) for e in events(db)]
    assert kinds == [("pending_attribution", None, 20), ("attribution", driver.id, 20)]
    assert events(db)[1].attributed_from_event_id == pending.id
    assert profile(db, driver).current_score == 80
    engine.resolve_attribution(db, officer_principal(s), c.id, driver.id, "again")  # a retry changes nothing
    db.commit()
    assert len(events(db)) == 2 and profile(db, driver).current_score == 80


def test_11_a_person_of_the_wrong_role_is_not_held_responsible(client, db, s):
    conductor = person(db, "Nuwan", PersonType.CONDUCTOR)
    c = case(db, s, conductor, target="driver")  # the complaint is against the driver, the person is a conductor
    finalize(client, c, action="fine")
    assert [(e.event_type, e.person_id) for e in events(db)] == [("pending_attribution", None)]
    assert events(db, conductor) == []


def test_12_complaints_against_owners_and_services_do_not_touch_scores(client, db, s):
    owner = person(db, "Owner", PersonType.OWNER)
    c = case(db, s, owner, target="owner")
    finalize(client, c, action="fine")
    assert events(db) == []


def test_13_drivers_and_conductors_are_scored_independently(client, db, s):
    driver, conductor = person(db), person(db, "Nuwan", PersonType.CONDUCTOR)
    finalize(client, case(db, s, driver, severity=s.mid), action="warning")        # written warning 5
    finalize(client, case(db, s, conductor, target="conductor", severity=s.high), action="fine")  # 10
    assert (profile(db, driver).current_score, profile(db, conductor).current_score) == (95, 90)
    assert {e.role for e in events(db, driver)} == {"driver"} and {e.role for e in events(db, conductor)} == {"conductor"}


def test_14_the_score_never_goes_below_zero_or_above_100(client, db, s):
    driver = person(db)
    for _ in range(5):
        finalize(client, case(db, s, driver, severity=s.critical), action="legal_action")  # 5 x 30 = 150
    p = profile(db, driver)
    assert (p.current_score, p.band, p.active_points) == (0, "critical", 150)
    assert 0 <= engine.score_from_points(-50, engine.active_policy(db)) <= 100  # a negative total cannot exceed 100


def test_15_only_the_most_severe_action_counts_for_one_violation(client, db, s):
    driver = person(db)
    c = case(db, s, driver, severity=s.high)
    finalize(client, c, action="warning")  # formal notice, 8
    assert profile(db, driver).current_score == 92
    # The decision is corrected to a suspension: the first deduction is reversed, not stacked on.
    engine_actor = officer_principal(s)
    decision = db.scalar(select(CaseDecision).where(CaseDecision.complaint_id == c.id))
    decision.action = DecisionAction.SUSPENSION
    engine.sync_complaint(db, engine_actor, db.get(Complaint, c.id), trigger="correction")
    db.commit()
    assert profile(db, driver).current_score == 80  # 100 - 20, never 100 - 8 - 20
    assert sorted(e.event_type for e in events(db, driver)) == ["deduction", "deduction", "reversal"]


# ---------------------------------------------------------------- idempotency, reversals, ledger


def test_16_reprocessing_a_complaint_is_idempotent(client, db, s):
    driver = person(db)
    c = case(db, s, driver, severity=s.high)
    finalize(client, c, action="fine")
    for _ in range(3):
        assert engine.sync_complaint(db, officer_principal(s), db.get(Complaint, c.id), trigger="retry") == []
        db.commit()
    assert len(events(db, driver)) == 1 and profile(db, driver).current_score == 90


def test_17_the_database_refuses_a_duplicate_idempotency_key_and_a_second_reversal(client, db, s):
    driver = person(db)
    c = case(db, s, driver, severity=s.high)
    finalize(client, c, action="fine")
    (e,) = events(db, driver)
    duplicate = dict(person_id=driver.id, role="driver", complaint_id=c.id, violation_ref="x", policy_id=e.policy_id, points=1,
                     event_type="deduction", effective_at=e.effective_at, idempotency_key=e.idempotency_key)
    db.add(PerformanceEvent(**duplicate))
    with pytest.raises(IntegrityError):
        db.flush()
    db.rollback()
    policy = engine.active_policy(db)
    assert engine.reverse_event(db, officer_principal(s), db.get(PerformanceEvent, e.id), policy, "first") is not None
    assert engine.reverse_event(db, officer_principal(s), db.get(PerformanceEvent, e.id), policy, "second") is None
    db.commit()
    assert [x.event_type for x in events(db, driver)] == ["deduction", "reversal"]
    db.add(PerformanceEvent(**{**duplicate, "idempotency_key": "other", "event_type": "reversal", "points": -10, "reversal_of_event_id": e.id}))
    with pytest.raises(IntegrityError):
        db.flush()  # the unique reversal index
    db.rollback()


def test_18_the_ledger_is_append_only(client, db, s):
    driver = person(db)
    finalize(client, case(db, s, driver), action="fine")
    (e,) = events(db, driver)
    for sql in ("UPDATE performance_events SET points = 0 WHERE id = :i", "DELETE FROM performance_events WHERE id = :i"):
        with pytest.raises(DBAPIError):
            db.execute(text(sql), {"i": e.id})
        db.rollback()
    assert len(events(db, driver)) == 1


def test_19_an_overturned_decision_reverses_the_deduction_and_keeps_the_original(client, db, s):
    driver = person(db)
    c = case(db, s, driver, severity=s.high)
    finalize(client, c, action="suspension")
    original = events(db, driver)[0]
    as_chairman(client)
    appeal = client.post("/api/l3/appeals", json={"person_id": driver.id, "complaint_id": c.id, "reason": "Wrong driver."})
    assert appeal.status_code == 201, appeal.text
    resolved = client.put(f"/api/l3/appeals/{appeal.json()['id']}/resolve", json={"resolution": "Overturned.", "outcome": "not_substantiated"})
    assert resolved.status_code == 200, resolved.text
    got = events(db, driver)
    assert [e.event_type for e in got] == ["deduction", "reversal", "zero_outcome"]
    reversal = got[1]
    assert (reversal.reversal_of_event_id, reversal.points) == (original.id, -20)
    assert (got[0].points, got[0].id) == (20, original.id)  # the original row is untouched
    assert profile(db, driver).current_score == 100


def test_20_an_appeal_that_moves_the_complaint_moves_the_deduction(client, db, s):
    first, second = person(db, "First"), person(db, "Second")
    c = case(db, s, first, severity=s.high)
    finalize(client, c, action="suspension")
    as_chairman(client)
    a = client.post("/api/l3/appeals", json={"person_id": first.id, "complaint_id": c.id, "reason": "Other driver."}).json()
    assert client.put(f"/api/l3/appeals/{a['id']}/resolve", json={"resolution": "Moved.", "relink_to_person_id": second.id}).status_code == 200
    assert (profile(db, first).current_score, profile(db, second).current_score) == (100, 80)
    assert [e.event_type for e in events(db, first)] == ["deduction", "reversal"]


def test_21_every_ledger_change_is_audited_in_the_same_transaction(client, db, s):
    driver = person(db)
    c = case(db, s, driver, severity=s.high)
    finalize(client, c, action="fine")
    (e,) = events(db, driver)
    rows = db.scalars(select(AuditLog).where(AuditLog.action == "performance.deduction")).all()
    assert len(rows) == 1 and rows[0].entity_id == e.id and rows[0].complaint_id == c.id
    assert rows[0].details["points"] == 10 and rows[0].details["person_id"] == driver.id
    # A failure after the event rolls the audit row back with it.
    other = person(db, "Other")
    c2 = case(db, s, other, severity=s.high)
    db.add(CaseDecision(complaint_id=c2.id, decided_by_user_id=s.officer.id, action=DecisionAction.FINE, reasoning="r", outcome=DecisionOutcome.SUBSTANTIATED))
    c2 = db.get(Complaint, c2.id)
    c2.decided_at = datetime.now(LOCAL)
    db.flush()
    engine.sync_complaint(db, officer_principal(s), c2, trigger="decision")
    db.rollback()
    assert events(db, other) == [] and db.query(AuditLog).filter_by(action="performance.deduction").count() == 1


def test_22_an_escalated_case_counts_only_after_the_level_three_decision(client, db, s):
    driver = person(db)
    c = escalate(client, case(db, s, driver, severity=s.critical))
    assert events(db, driver) == []  # escalated, waiting for the chairman
    as_chairman(client)
    assert client.put(f"{L3}/{c.id}/decision", json=decision_body(action="legal_action")).status_code == 200
    assert events(db, driver) == []  # a recorded decision is still a draft
    assert client.post(f"{L3}/{c.id}/solution-document", json=DOCUMENT).status_code == 201
    (e,) = events(db, driver)
    assert (e.points, profile(db, driver).current_score) == (30, 70)


def test_23_nothing_before_the_policy_period_counts_and_a_reversal_follows_its_event(client, db, s):
    driver = person(db)
    c = case(db, s, driver, severity=s.high)
    finalize(client, c, action="fine")
    (e,) = events(db, driver)
    policy = engine.active_policy(db)
    old = datetime(2025, 12, 31, 12, tzinfo=LOCAL)
    db.execute(text("ALTER TABLE performance_events DISABLE TRIGGER performance_events_append_only"))
    db.execute(text("UPDATE performance_events SET effective_at = :d WHERE id = :i"), {"d": old, "i": e.id})
    db.execute(text("ALTER TABLE performance_events ENABLE TRIGGER performance_events_append_only"))
    db.commit()
    assert engine.calculate(db, driver.id, "driver", policy)[:2] == (100, 0)
    engine.reverse_event(db, officer_principal(s), db.get(PerformanceEvent, e.id), policy, "late")
    db.commit()
    assert engine.calculate(db, driver.id, "driver", policy)[:2] == (100, 0)  # the reversal does not subtract twice


def test_24_rebuilding_the_projection_repairs_a_wrong_score_and_is_repeatable(client, db, s):
    driver, clean = person(db), person(db, "Clean")
    finalize(client, case(db, s, driver, severity=s.high), action="suspension")
    engine.ensure_profile(db, clean.id, "driver")
    db.query(PerformanceProfile).filter_by(person_id=driver.id).update({"current_score": 100, "band": "excellent", "active_points": 0})
    db.query(PerformanceProfile).filter_by(person_id=clean.id).update({"current_score": 12, "band": "critical"})
    db.commit()
    first = engine.rebuild_projections(db, None)
    db.commit()
    assert first["changed"] == 2 and profile(db, driver).current_score == 80 and profile(db, clean).current_score == 100
    again = engine.rebuild_projections(db, None)
    db.commit()
    assert again["changed"] == 0
    assert db.query(AuditLog).filter_by(action="performance.projection_rebuild").count() == 2


def test_25_two_requests_for_the_same_complaint_write_one_event(client, db, s):
    driver = person(db)
    c = case(db, s, driver, severity=s.high)
    decision = CaseDecision(complaint_id=c.id, decided_by_user_id=s.officer.id, action=DecisionAction.FINE, reasoning="r", outcome=DecisionOutcome.SUBSTANTIATED)
    db.add(decision)
    c.decided_at = datetime.now(LOCAL)
    db.commit()
    failures = []

    def run():
        try:
            with SessionLocal() as session:
                locked = session.scalar(select(Complaint).where(Complaint.id == c.id).with_for_update())
                engine.sync_complaint(session, officer_principal(s), locked, trigger="race")
                session.commit()
        except Exception as exc:  # pragma: no cover
            failures.append(exc)

    threads = [threading.Thread(target=run) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert failures == [] and len(events(db, driver)) == 1 and profile(db, driver).current_score == 90


# ---------------------------------------------------------------- the Level 1 API


def standings(db, s, client):
    """Three drivers (two tie on 90), one clean, and one conductor, built through the real flow."""
    a, b, c_, d = person(db, "Anura", number="DRV-1"), person(db, "Bimal", number="DRV-2"), person(db, "Chamara", number="DRV-3"), person(db, "Dilan", number="DRV-4")
    k = person(db, "Kumari", PersonType.CONDUCTOR, "CON-1")
    finalize(client, case(db, s, a, severity=s.high), action="fine")
    finalize(client, case(db, s, b, severity=s.high), action="fine")
    finalize(client, case(db, s, c_, severity=s.high), action="suspension")
    finalize(client, case(db, s, k, target="conductor"), action="warning")
    engine.ensure_all_profiles(db)
    db.commit()
    return a, b, c_, d, k


def test_26_the_leaderboard_ranks_by_score_with_shared_ranks_and_a_stable_order(client, db, s):
    a, b, c_, d, k = standings(db, s, client)
    as_l1(client)
    r = client.get(f"{API}/leaderboard", params={"role": "driver"}).json()
    assert [(x["name"], x["rank"], x["score"], x["band_label"]) for x in r["items"]] == [
        ("Dilan", 1, 100, "Excellent"), ("Anura", 2, 90, "Excellent"), ("Bimal", 2, 90, "Excellent"), ("Chamara", 4, 80, "Good"),
    ]
    assert r["total"] == 4 and r["policy_version"] == 1
    conductors = client.get(f"{API}/leaderboard", params={"role": "conductor"}).json()["items"]
    assert [(x["name"], x["rank"], x["score"]) for x in conductors] == [("Kumari", 1, 98)]


def test_27_the_leaderboard_filters_sorts_and_pages_on_the_server(client, db, s):
    standings(db, s, client)
    as_l1(client)
    get = lambda **p: client.get(f"{API}/leaderboard", params={"role": "driver", **p}).json()  # noqa: E731
    assert [x["name"] for x in get(search="nur")["items"]] == ["Anura"]
    assert [x["name"] for x in get(search="DRV-3")["items"]] == ["Chamara"]
    assert get(search="%")["total"] == 0  # a wildcard is searched for literally
    assert [x["name"] for x in get(performance_band="good")["items"]] == ["Chamara"]
    assert [x["name"] for x in get(sort="name")["items"]] == ["Anura", "Bimal", "Chamara", "Dilan"]
    assert [x["name"] for x in get(sort="score_asc")["items"]][0] == "Chamara"
    page2 = get(page=2, page_size=3)
    assert (page2["total"], [x["name"] for x in page2["items"]]) == (4, ["Chamara"])
    assert client.get(f"{API}/leaderboard", params={"page_size": 1000}).status_code == 422
    assert client.get(f"{API}/leaderboard", params={"role": "owner"}).status_code == 422
    assert client.get(f"{API}/leaderboard", params={"sort": "name; drop table"}).status_code == 422
    area_filter = get(area=s.galle.id)
    assert area_filter["total"] == 3  # the three with a Galle complaint; the clean one has no area yet


def test_28_date_filters_change_the_reported_counts_never_the_score(client, db, s):
    a, *_ = standings(db, s, client)
    as_l1(client)
    today = datetime.now(LOCAL).date()
    far = (today - timedelta(days=400)).isoformat()
    whole = client.get(f"{API}/leaderboard", params={"role": "driver"}).json()["items"]
    narrow = client.get(f"{API}/leaderboard", params={"role": "driver", "start_date": far, "end_date": far}).json()["items"]
    assert {x["name"]: x["score"] for x in whole} == {x["name"]: x["score"] for x in narrow}
    assert {x["name"]: x["rank"] for x in whole} == {x["name"]: x["rank"] for x in narrow}
    assert sum(x["received_complaints"] for x in narrow) == 0 and sum(x["received_complaints"] for x in whole) == 3
    assert client.get(f"{API}/leaderboard", params={"start_date": today.isoformat(), "end_date": far}).status_code == 422


def test_29_the_overview_cards_are_derived_from_the_database(client, db, s):
    standings(db, s, client)
    finalize(client, case(db, s, None, subject_person_text="Unknown"), action="fine")
    as_l1(client)
    o = client.get(f"{API}/overview").json()
    assert (o["registered_drivers"], o["registered_conductors"], o["confirmed_violations"]) == (4, 1, 4)
    assert o["personnel_requiring_review"] == 0 and o["pending_attribution"] == 1
    assert o["bands"]["excellent"] == 3 + 1 and o["bands"]["good"] == 1
    assert [a["name"] for a in o["areas"]] == ["Galle", "Matara"]
    assert o["policy"]["is_demonstration"] is True and {r["code"] for r in o["policy"]["rules"]} >= {"fine", "suspension"}


def test_30_only_level_one_may_read_and_nobody_may_write(client, db, s):
    a, *_ = standings(db, s, client)
    urls = [f"{API}/overview", f"{API}/leaderboard", f"{API}/people/{a.id}", f"{API}/people/{a.id}/history", f"{API}/people/{a.id}/complaints"]
    client.post("/api/auth/logout")
    assert [client.get(u).status_code for u in urls] == [401] * 5
    sign_in_as(client, "gihan@sprpta.test")
    assert [client.get(u).status_code for u in urls] == [403] * 5
    as_chairman(client)
    assert [client.get(u).status_code for u in urls] == [403] * 5
    as_l1(client)
    assert [client.get(u).status_code for u in urls] == [200] * 5
    for u in (f"{API}/people/{a.id}", f"{API}/leaderboard", f"{API}/people/{a.id}/score", f"{API}/policy"):
        for method in ("post", "put", "patch"):
            assert getattr(client, method)(u, json={"score": 100}).status_code in (404, 405), (method, u)
        assert client.delete(u).status_code in (404, 405), u
    assert client.get(f"{API}/people/999999").status_code == 404
    assert client.get(f"{API}/people/0").status_code == 422


def test_31_person_details_history_and_complaints_show_reversals_and_hide_confidential_notes(client, db, s):
    driver = person(db, number="DRV-9")
    c = case(db, s, driver, severity=s.high)
    finalize(client, c, action="suspension")
    as_chairman(client)
    a = client.post("/api/l3/appeals", json={"person_id": driver.id, "complaint_id": c.id, "reason": "Wrong driver."}).json()
    client.put(f"/api/l3/appeals/{a['id']}/resolve", json={"resolution": "Overturned.", "outcome": "not_substantiated"})
    c2 = case(db, s, driver, severity=s.mid)
    finalize_as_officer(client, c2)
    as_l1(client)
    d = client.get(f"{API}/people/{driver.id}").json()
    assert (d["name"], d["registration_id"], d["role"], d["score"], d["band_label"], d["rank"]) == ("Kasun Bandara", "DRV-9", "driver", 95, "Excellent", 1)
    assert d["counts"] == {"received": 2, "pending": 0, "confirmed": 1, "dismissed": 1}
    assert d["effective_actions"] == [{"label": "Written warning", "count": 1, "points": 5}]
    assert d["active_points"] == 5 and d["limited_history"] is True and d["policy"]["version"] == 1
    assert d["chart_available"] is True and d["chart"][0]["score"] == 100
    h = client.get(f"{API}/people/{driver.id}/history").json()
    assert [(e["event_type"], e["points"], e["status"]) for e in h["items"]][::-1] == [
        ("deduction", 20, "reversed"), ("reversal", -20, "reversal"), ("zero_outcome", 0, "applied"), ("deduction", 5, "applied"),
    ]
    assert all(e["complaint_reference"] for e in h["items"])
    comps = client.get(f"{API}/people/{driver.id}/complaints").json()
    assert {x["reference_number"]: x["stage"] for x in comps["items"]} == {c.reference_number: "dismissed", c2.reference_number: "confirmed"}
    assert "Secret reasoning" not in str([d, h, comps]) and "reasoning" not in str([d, h, comps])


def finalize_as_officer(client, c):
    sign_in_as(client, "gihan@sprpta.test")
    finalize(client, c, action="warning")


def test_32_a_complaints_performance_impact_follows_its_real_state(client, db, s):
    driver = person(db)
    open_case = case(db, s, driver)
    unknown = case(db, s, None, subject_person_text="Somebody")
    as_l1(client)
    impact = lambda c: client.get(f"{API}/complaints/{c.id}/impact").json()  # noqa: E731
    assert impact(open_case)["state"] == "investigation_pending" and impact(open_case)["points"] == 0
    assert impact(unknown) is None  # nobody real, nothing happened: nothing is shown
    sign_in_as(client, "gihan@sprpta.test")
    finalize(client, open_case, action="fine")
    finalize(client, unknown, action="fine")
    dismissed = case(db, s, driver)
    finalize(client, dismissed, action="no_action", outcome="not_substantiated")
    as_l1(client)
    assert (impact(open_case)["state"], impact(open_case)["points"]) == ("applied", 10)
    assert impact(unknown)["state"] == "pending_attribution"
    assert impact(dismissed)["state"] == "dismissed"
    sign_in_as(client, "gihan@sprpta.test")
    waiting = case(db, s, driver)
    escalate(client, waiting)
    as_l1(client)
    assert impact(waiting)["state"] == "pending_approval"
    assert client.get(f"{API}/complaints/999999/impact").status_code == 404


def test_33_a_row_shows_the_points_deducted_and_a_short_list_keeps_the_true_rank(client, db, s):
    a, b, c_, d, k = standings(db, s, client)
    as_l1(client)
    whole = client.get(f"{API}/leaderboard", params={"role": "driver"}).json()["items"]
    assert {x["name"]: x["points_deducted"] for x in whole} == {"Anura": 10, "Bimal": 10, "Chamara": 20, "Dilan": 0}
    # what a directory page asks for: only these people, with their rank among everyone
    narrow = client.get(f"{API}/leaderboard", params={"role": "driver", "person_ids": f"{a.id},{c_.id}"}).json()
    assert narrow["total"] == 2 and {x["name"]: (x["rank"], x["score"]) for x in narrow["items"]} == {"Anura": (2, 90), "Chamara": (4, 80)}
    # the filter takes numbers only, and it cannot reach a person of the other role
    assert client.get(f"{API}/leaderboard", params={"role": "driver", "person_ids": "1;drop"}).status_code == 422
    assert client.get(f"{API}/leaderboard", params={"role": "driver", "person_ids": str(k.id)}).json()["total"] == 0


def test_34_a_buss_history_names_people_only_through_confirmed_ledger_events(client, db, s):
    from app.services import bus_history_service

    a, b, c_, d, k = standings(db, s, client)
    db.expire_all()
    history = bus_history_service.history(db, s.bus.vehicle_number)
    assert history.found and history.confirmed_violations == 4
    assert {(p.name, p.role, p.score) for p in history.people} == {
        ("Anura", "driver", 90), ("Bimal", "driver", 90), ("Chamara", "driver", 80), ("Kumari", "conductor", 98),
    }
    assert all(p.name != "Dilan" for p in history.people)  # a clean driver with no confirmed violation is not listed
