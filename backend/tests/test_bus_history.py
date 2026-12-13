"""A bus's complaint history and risk overview: confirmed violations apart from complaints, no guilt from complaints alone."""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.enums import ComplaintStatus as S, DecisionAction, DecisionOutcome, PersonType
from app.core.timezone import LOCAL
from app.models import CaseDecision, Complaint, ComplaintCategory, Person, Severity, SystemSetting
from app.services import bus_history_service as hist
from tests.test_l1_complaints import URL, lists  # noqa: F401  (lists is a fixture)


@pytest.fixture
def world(db, lists):
    lists.high = db.scalar(select(Severity).where(Severity.name == "High"))
    lists.critical = Severity(name="Critical", rank=1, forward_days=0, decide_days=1, close_days=2, rating_weight=5)
    lists.speeding = ComplaintCategory(name="Dangerous Driving")
    db.add_all([lists.critical, lists.speeding])
    db.commit()
    return lists


def file(db, w, n, status=S.FORWARDED, *, days_ago=3, category=None, severity=None, outcome=None):
    stamp = datetime.now(LOCAL) - timedelta(days=days_ago)
    c = Complaint(
        vehicle_id=w.vehicle.id, vehicle_number_entered=w.vehicle.vehicle_number, area_id=w.area.id, subject=f"c{n}", description="d",
        complaint_date=stamp.date(), status=status, reference_number=f"SPRPTA-2026-{n:06d}", registered_at=stamp,
        category_id=(category or w.category).id, severity_id=(severity or w.severity).id, medium_id=w.medium.id, is_anonymous=True,
        assigned_l2_user_id=w.officer.id,
    )
    if outcome:
        c.decided_at = stamp
    if status == S.REJECTED:
        c.rejection_type, c.rejection_reason, c.rejected_at = "invalid", "Not a complaint", stamp
    db.add(c)
    db.flush()
    if outcome:
        db.add(CaseDecision(complaint_id=c.id, decided_by_user_id=w.officer.id, action=DecisionAction.WARNING, reasoning="r", outcome=outcome))
    db.commit()
    return c


def test_counts_follow_the_statuses_and_confirmed_violations_are_kept_apart(db, world):
    file(db, world, 1, S.FORWARDED)
    file(db, world, 2, S.UNDER_REVIEW)
    file(db, world, 3, S.CLOSED, outcome=DecisionOutcome.SUBSTANTIATED)
    file(db, world, 4, S.CLOSED, outcome=DecisionOutcome.NOT_SUBSTANTIATED)
    file(db, world, 5, S.REJECTED)
    h = hist.history(db, "sp nb-2345")
    assert (h.total, h.pending, h.under_investigation, h.resolved, h.rejected) == (5, 1, 1, 2, 1)
    assert h.confirmed_violations == 1 and h.unverified == 3  # not rejected, not confirmed: still only complaints
    assert h.top_category == "Overcharging" and h.latest_complaint == date.today() - timedelta(days=3)
    assert h.district == "Galle"


def test_the_period_filters_by_registration_date(db, world):
    file(db, world, 1, days_ago=3)
    file(db, world, 2, days_ago=20)
    file(db, world, 3, days_ago=60)
    file(db, world, 4, days_ago=200)
    counts = {p: hist.history(db, "SP NB-2345", p).total for p in ("7d", "30d", "90d", "12m", "all")}
    assert counts == {"7d": 1, "30d": 2, "90d": 3, "12m": 4, "all": 4}


def test_many_complaints_alone_never_make_a_bus_high_risk(db, world):
    for n in range(1, 12):
        file(db, world, n, days_ago=n)
    risk = hist.history(db, "SP NB-2345").risk
    assert risk.level == "moderate" and risk.confirmed_in_window == 0 and "not yet confirmed" in " ".join(risk.basis)


def test_confirmed_violations_weighted_by_severity_set_the_level(db, world):
    assert hist.history(db, "SP NB-2345").risk.level == "low"
    file(db, world, 1, S.CLOSED, outcome=DecisionOutcome.SUBSTANTIATED, severity=world.severity)  # High = 3
    assert hist.history(db, "SP NB-2345").risk.level == "moderate"
    file(db, world, 2, S.CLOSED, outcome=DecisionOutcome.SUBSTANTIATED, severity=world.severity)  # 6
    assert hist.history(db, "SP NB-2345").risk.level == "high"


def test_one_confirmed_critical_violation_is_high_and_an_old_one_is_not_counted(db, world):
    file(db, world, 1, S.CLOSED, outcome=DecisionOutcome.SUBSTANTIATED, severity=world.critical, days_ago=800)
    assert hist.history(db, "SP NB-2345").risk.level == "low"  # outside the twelve months
    file(db, world, 2, S.CLOSED, outcome=DecisionOutcome.SUBSTANTIATED, severity=world.critical, days_ago=10)
    assert hist.history(db, "SP NB-2345").risk.level == "high"


def test_the_rules_are_settings(db, world):
    file(db, world, 1, S.CLOSED, outcome=DecisionOutcome.SUBSTANTIATED, severity=world.severity)
    db.add(SystemSetting(key=hist.SETTING_KEY, value={"moderate_from": 10, "high_from": 20}))
    db.commit()
    assert hist.history(db, "SP NB-2345").risk.level == "low"


def test_repeat_indicators_name_the_category_and_count(db, world):
    file(db, world, 1, category=world.speeding)
    file(db, world, 2, category=world.speeding)
    file(db, world, 3)
    reps = hist.history(db, "SP NB-2345").repeats
    assert [(r.category, r.count) for r in reps] == [("Dangerous Driving", 2)]


def test_an_unknown_number_has_no_history(db, world):
    assert hist.history(db, "ZZ-0000").found is False


def test_the_endpoint_is_level_one_and_returns_no_complainant_details(client, db, world):
    file(db, world, 1)
    body = client.get(f"{URL}/lookup/bus-history", params={"number": "SP NB-2345", "period": "30d"}).json()
    assert body["found"] and body["total"] == 1 and body["risk"]["level"] == "low"
    assert "complainant_name" not in str(body) and "contact" not in str(body)
    assert client.get(f"{URL}/lookup/bus-history", params={"number": "x", "period": "bad"}).status_code == 422
    client.post("/api/auth/logout")
    assert client.get(f"{URL}/lookup/bus-history", params={"number": "SP NB-2345"}).status_code == 401
