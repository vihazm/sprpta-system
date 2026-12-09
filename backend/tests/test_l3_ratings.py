"""Staff ratings and their appeals (UC-L3-06, UC-L3-07, F-34): the formula, the rolling window, the snapshots that
record each change, and Level 3 resolving an appeal."""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.enums import ComplaintStatus, DecisionAction, DecisionOutcome, PersonType, RecommendationStatus, RecommendationType
from app.core.roles import UserRole
from app.core.timezone import LOCAL
from app.models import AuditLog, CaseDecision, Person, RatingSnapshot, Recommendation, Severity, SystemSetting
from app.services import rating_service
from tests.conftest import make_user
from tests.test_l2_cases import area, forwarded  # noqa: F401  (area is a fixture)
from tests.test_l3_cases import as_chairman, decide_and_document, escalate

RATINGS = "/api/l3/ratings"
APPEALS = "/api/l3/appeals"


@pytest.fixture
def chair(db, area):
    area.chairman = make_user(db, "chairman@sprpta.test", UserRole.L3, full_name="Chairman Silva")
    area.high = Severity(name="High", rank=2, forward_days=1, decide_days=3, close_days=7, rating_weight=4)
    db.add(area.high)
    db.commit()
    return area


def person(db, name="Kasun Bandara", kind=PersonType.DRIVER) -> Person:
    p = Person(full_name=name, person_type=kind)
    db.add(p)
    db.commit()
    return p


def decided(db, s, who, severity, outcome=DecisionOutcome.SUBSTANTIATED, days_ago=1):
    """A case against `who` whose decision is final, as it is once the solution document exists."""
    when = datetime.now(LOCAL) - timedelta(days=days_ago)
    c = forwarded(db, s, severity=severity, subject_person_id=who.id, status=ComplaintStatus.AWAITING_IMPLEMENTATION, decided_at=when)
    db.add(CaseDecision(
        complaint_id=c.id, decided_by_user_id=s.officer.id, action=DecisionAction.WARNING, reasoning="Reasons.",
        outcome=outcome, decided_at=when,
    ))
    db.commit()
    return c


def commend(db, s, who, verified=True, times=1) -> list[Recommendation]:
    made = []
    for n in range(times):
        r = Recommendation(
            recommendation_type=RecommendationType.COMMENDATION, title=f"Helpful {n}", details="Helped a rider.",
            entered_by_user_id=s.l1.id, subject_person_id=who.id,
            status=RecommendationStatus.COMMENDATION_VERIFIED if verified else RecommendationStatus.NEW,
            verified_at=datetime.now(LOCAL) if verified else None,
        )
        db.add(r)
        made.append(r)
    db.commit()
    return made


def rating(client, who):
    response = client.get(f"{RATINGS}/{who.id}")
    assert response.status_code == 200, response.text
    return response.json()


# ---------------------------------------------------------------- access


def test_only_level_three_sees_ratings_and_appeals(client, db, chair):
    driver = person(db)
    urls = [RATINGS, f"{RATINGS}/{driver.id}", APPEALS]
    for url in urls:
        assert client.get(url).status_code == 403  # the signed-in area officer
    assert client.post(APPEALS, json={"person_id": driver.id, "reason": "Wrong."}).status_code == 403
    as_chairman(client)
    for url in urls:
        assert client.get(url).status_code == 200
    client.post("/api/auth/logout")
    assert client.get(RATINGS).status_code == 401


# ---------------------------------------------------------------- the formula


def test_the_example_in_the_flow_document_scores_77_and_is_good(client, db, chair):
    driver = person(db)
    decided(db, chair, driver, chair.high)
    decided(db, chair, driver, chair.low)
    commend(db, chair, driver)
    as_chairman(client)
    r = rating(client, driver)
    assert (r["penalty"], r["credits"], r["score"], r["band"]) == (5, 1, 77, "good")  # 100 - 5 x 5 + 2 x 1
    assert [c["weight"] for c in r["complaints"]] == [1, 4]
    assert r["formula"] == {
        "penalty_multiplier": 5, "credit_value": 2, "credit_cap": 10, "window_months": 12, "formula_version": 1,
    }


def test_a_person_with_nothing_against_them_scores_100(client, db, chair):
    as_chairman(client)
    r = rating(client, person(db))
    assert (r["score"], r["band"], r["complaints"], r["pending"], r["commendations"]) == (100, "excellent", [], [], [])


def test_partly_substantiated_counts_half_and_not_substantiated_counts_nothing(client, db, chair):
    driver = person(db)
    decided(db, chair, driver, chair.high, DecisionOutcome.PARTLY_SUBSTANTIATED)  # 2
    decided(db, chair, driver, chair.critical, DecisionOutcome.NOT_SUBSTANTIATED)  # 0
    as_chairman(client)
    r = rating(client, driver)
    assert (r["penalty"], r["score"], r["band"]) == (2, 90, "excellent")
    assert {c["outcome"]: c["weight"] for c in r["complaints"]} == {"partly_substantiated": 2, "not_substantiated": 0}


def test_a_pending_complaint_is_listed_but_not_counted(client, db, chair):
    driver = person(db)
    open_case = forwarded(db, chair, severity=chair.critical, subject_person_id=driver.id)
    draft = forwarded(db, chair, subject_person_id=driver.id)  # a decision that is only a draft has no decided_at
    db.add(CaseDecision(
        complaint_id=draft.id, decided_by_user_id=chair.officer.id, action=DecisionAction.WARNING, reasoning="Maybe.",
        outcome=DecisionOutcome.SUBSTANTIATED,
    ))
    db.commit()
    as_chairman(client)
    r = rating(client, driver)
    assert r["score"] == 100 and r["complaints"] == []
    assert {p["complaint_id"] for p in r["pending"]} == {open_case.id, draft.id}


def test_credits_stop_at_the_cap_and_the_score_stays_between_0_and_100(client, db, chair):
    praised, bad, mixed = person(db, "Praised"), person(db, "Bad"), person(db, "Mixed")
    commend(db, chair, praised, times=12)
    for _ in range(3):
        decided(db, chair, bad, chair.critical)  # 24 x 5 = 120 below zero
    for _ in range(3):
        decided(db, chair, mixed, chair.high)  # 12 x 5 = 60
    commend(db, chair, mixed, times=12)
    as_chairman(client)
    assert (rating(client, praised)["credits"], rating(client, praised)["score"]) == (10, 100)
    assert (rating(client, bad)["score"], rating(client, bad)["band"]) == (0, "poor")
    assert (rating(client, mixed)["score"], rating(client, mixed)["credits"]) == (60, 10)  # 100 - 60 + 20


def test_only_the_last_twelve_months_count(client, db, chair):
    driver = person(db)
    decided(db, chair, driver, chair.high, days_ago=400)  # too old
    decided(db, chair, driver, chair.low, days_ago=300)
    as_chairman(client)
    r = rating(client, driver)
    assert r["score"] == 95 and len(r["complaints"]) == 1
    assert date.fromisoformat(r["window_end"]) - date.fromisoformat(r["window_start"]) >= timedelta(days=365)


def test_the_window_steps_back_whole_months():
    assert rating_service._months_back(date(2026, 12, 9), 12) == date(2025, 12, 9)
    assert rating_service._months_back(date(2026, 3, 31), 1) == date(2026, 2, 28)
    assert rating_service._months_back(date(2026, 2, 10), 12) == date(2025, 2, 10)
    assert rating_service._months_back(date(2026, 1, 15), 3) == date(2025, 10, 15)


def test_the_constants_the_administrator_sets_are_the_ones_used(client, db, chair):
    driver = person(db)
    decided(db, chair, driver, chair.high)
    db.add(SystemSetting(key="rating.penalty_multiplier", value=10))
    db.add(SystemSetting(key="rating.formula_version", value=2))
    db.commit()
    as_chairman(client)
    r = rating(client, driver)
    assert r["score"] == 60 and r["band"] == "needs_improvement"  # 100 - 10 x 4
    assert r["formula"]["penalty_multiplier"] == 10 and r["formula"]["formula_version"] == 2


def test_owners_are_not_rated(client, db, chair):
    owner = person(db, "Bus Owner", PersonType.OWNER)
    as_chairman(client)
    assert client.get(f"{RATINGS}/{owner.id}").status_code == 404
    assert owner.id not in {row["person_id"] for row in client.get(RATINGS).json()["items"]}
    assert client.post(APPEALS, json={"person_id": owner.id, "reason": "No."}).status_code == 404


# ---------------------------------------------------------------- the list


def test_the_list_puts_the_lowest_score_first_and_filters(client, db, chair):
    bad = person(db, "Anura Silva")
    ok = person(db, "Buddhika Perera")
    person(db, "Chamara Dias", PersonType.CONDUCTOR)
    decided(db, chair, bad, chair.critical)  # 60, needs improvement
    decided(db, chair, ok, chair.low)  # 95
    as_chairman(client)

    page = client.get(RATINGS).json()
    assert [row["name"] for row in page["items"]] == ["Anura Silva", "Buddhika Perera", "Chamara Dias"]
    assert page["total"] == 3 and page["items"][0]["band"] == "needs_improvement"

    def names(**query):
        return [row["name"] for row in client.get(RATINGS, params=query).json()["items"]]

    assert names(band="needs_improvement") == ["Anura Silva"]
    assert names(band="excellent") == ["Buddhika Perera", "Chamara Dias"]
    assert names(band="poor") == [] and names(band="good") == []
    assert names(person_type="conductor") == ["Chamara Dias"]
    assert names(search="perera") == ["Buddhika Perera"]


def test_the_list_pages_in_25s(client, db, chair):
    db.add_all(Person(full_name=f"Driver {n:02d}", person_type=PersonType.DRIVER) for n in range(30))
    db.commit()
    as_chairman(client)
    first, second = client.get(RATINGS).json(), client.get(RATINGS, params={"page": 2}).json()
    assert first["total"] == 30 and len(first["items"]) == 25 and len(second["items"]) == 5


# ---------------------------------------------------------------- snapshots


def test_a_decision_with_its_document_stores_a_snapshot(client, db, chair):
    driver = person(db)
    case = escalate(client, forwarded(db, chair, severity=chair.critical, subject_person_id=driver.id))
    as_chairman(client)
    assert decide_and_document(client, case.id).status_code == 201

    r = rating(client, driver)
    assert r["score"] == 60 and [h["trigger"] for h in r["history"]] == ["outcome_change"]
    snapshot = db.scalar(select(RatingSnapshot).where(RatingSnapshot.person_id == driver.id))
    assert snapshot.formula_version == 1 and float(snapshot.penalty) == 8
    assert snapshot.breakdown["complaints"][0]["complaint_id"] == case.id


def test_a_draft_decision_changes_nothing_until_the_document_exists(client, db, chair):
    driver = person(db)
    case = forwarded(db, chair, subject_person_id=driver.id)
    assert client.put(f"/api/l2/cases/{case.id}/decision", json={
        "action": "warning", "outcome": "substantiated", "reasoning": "Looks right.",
    }).status_code == 200
    as_chairman(client)
    assert rating(client, driver)["score"] == 100 and rating(client, driver)["history"] == []


def test_verifying_a_commendation_stores_a_snapshot_and_unverifying_does_too(client, db, chair):
    conductor = person(db, kind=PersonType.CONDUCTOR)
    (commendation,) = commend(db, chair, conductor, verified=False)
    as_chairman(client)
    url = f"/api/l3/recommendations/{commendation.id}/status"
    assert client.put(url, json={"status": "commendation_verified"}).status_code == 200
    assert rating(client, conductor)["credits"] == 1
    assert client.put(url, json={"status": "declined"}).status_code == 200
    r = rating(client, conductor)
    assert r["credits"] == 0
    assert [h["trigger"] for h in r["history"]] == ["commendation_verified"] * 2
    assert [h["score"] for h in r["history"]] == [100, 100]  # capped at 100


