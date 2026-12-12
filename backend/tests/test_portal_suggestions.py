"""Suggestions from the complainant portal: sent, checked by Level 1, then in the recommendation register."""

import pytest
from sqlalchemy import select

from app.core.enums import PersonType, RecommendationStatus
from app.core.roles import UserRole
from app.models import AuditLog, ComplaintMedium, Person, Recommendation
from app.services.portal_suggestion_service import WAITING_LIMIT
from tests.conftest import make_complainant, make_user, sign_in

CP = "/api/cp/suggestions"
L1 = "/api/l1/recommendations/portal"
L2 = "/api/l2/recommendations"


class World:
    pass


@pytest.fixture
def world(db, client, galle) -> World:
    w = World()
    w.portal = ComplaintMedium(name="Portal", is_system=True)
    w.person = Person(full_name="Chaminda Rathnayake", person_type=PersonType.CONDUCTOR)
    db.add_all([w.portal, w.person])
    db.commit()
    w.account = make_complainant(db, "client@sprpta.test", phone="+94712345678")
    w.l1 = make_user(db, "office@sprpta.test", UserRole.L1)
    w.l2 = make_user(db, "officer@sprpta.test", UserRole.L2, area_id=galle.id)
    assert sign_in(client, "client@sprpta.test").status_code == 200
    return w


def improvement(**changes) -> dict:
    body = {
        "recommendation_type": "improvement",
        "title": "A shelter at the Galle stand",
        "details": "Passengers wait in the rain. A roof over the waiting area would help.",
    }
    return {**body, **changes}


def praise(**changes) -> dict:
    body = {
        "recommendation_type": "commendation",
        "title": "A helpful conductor",
        "details": "The conductor helped my mother off the bus and carried her bag.",
        "person_note": "Conductor of bus NB-2345, Galle - Matara, morning trip",
    }
    return {**body, **changes}


def as_user(client, login: str) -> None:
    client.post("/api/auth/logout")
    assert sign_in(client, login).status_code == 200


def test_only_complainants_use_the_portal_side_and_only_level_one_checks(client, db, world):
    as_user(client, "officer@sprpta.test")
    assert client.get(CP).status_code == 403
    assert client.get(L1).status_code == 403
    client.post("/api/auth/logout")
    assert client.get(CP).status_code == 401


def test_a_sent_suggestion_waits_for_the_level_one_check(client, db, world):
    sent = client.post(CP, json=improvement())
    assert sent.status_code == 201, sent.text
    body = sent.json()
    assert (body["step"], body["status_label"], body["outcome"], body["can_delete"]) == (
        1, "Submitted (awaiting Level 1 check)", "open", True,
    )
    assert body["person_note"] is None
    row = db.get(Recommendation, body["id"])
    assert (row.entered_by_user_id, row.complainant_account_id, row.status) == (None, world.account.id, RecommendationStatus.NEW)
    audit = db.scalar(select(AuditLog).where(AuditLog.action == "recommendation.submit_portal"))
    assert audit.actor_account_id == world.account.id
    assert [s["id"] for s in client.get(CP).json()] == [body["id"]]

    # Not in the register until Level 1 has checked it.
    as_user(client, "officer@sprpta.test")
    assert client.get(L2).json()["total"] == 0
    assert client.get(f"{L2}/{body['id']}").status_code == 404


def test_a_commendation_needs_to_say_who_and_an_improvement_drops_the_person(client, db, world):
    missing = client.post(CP, json=praise(person_note="  "))
    assert missing.status_code == 422 and missing.json()["detail"]["code"] == "person_required"
    kept = client.post(CP, json=improvement(person_note="someone")).json()
    assert kept["person_note"] is None
    assert client.post(CP, json=improvement(title=" ")).status_code == 422


def test_level_one_accepts_a_commendation_with_the_person_and_the_register_shows_it(client, db, world):
    sid = client.post(CP, json=praise()).json()["id"]

    as_user(client, "office@sprpta.test")
    waiting = client.get(L1).json()
    assert [(s["id"], s["person_note"], s["complainant"], s["contact"]) for s in waiting] == [
        (sid, "Conductor of bus NB-2345, Galle - Matara, morning trip", "Test Client", "+94712345678"),
    ]
    assert client.get("/api/l1/dashboard").json()["queues"]["portal_suggestions"] == 1
    refused = client.post(f"{L1}/{sid}/accept", json={})
    assert refused.status_code == 422 and refused.json()["detail"]["code"] == "person_required"
    assert client.post(f"{L1}/{sid}/accept", json={"subject_person_id": world.person.id}).status_code == 204
    assert client.get(L1).json() == []
    assert client.post(f"{L1}/{sid}/accept", json={"subject_person_id": world.person.id}).status_code == 404

    db.expire_all()
    row = db.get(Recommendation, sid)
    assert (row.entered_by_user_id, row.subject_person_id, row.medium_id) == (world.l1.id, world.person.id, world.portal.id)
    assert row.checked_at is not None

    as_user(client, "officer@sprpta.test")
    detail = client.get(f"{L2}/{sid}").json()
    assert (detail["medium"], detail["person"], detail["status"]) == ("Portal", "Chaminda Rathnayake", "new")

    as_user(client, "client@sprpta.test")
    mine = client.get(f"{CP}/{sid}").json()
    assert (mine["step"], mine["status_label"], mine["can_delete"]) == (2, "Received", False)
    assert mine["step_dates"][1] is not None
    assert client.delete(f"{CP}/{sid}").status_code == 409


def test_the_complainant_follows_the_status_level_three_sets(client, db, world):
    sid = client.post(CP, json=improvement()).json()["id"]
    as_user(client, "office@sprpta.test")
    assert client.post(f"{L1}/{sid}/accept", json={"subject_person_id": world.person.id}).status_code == 204
    row = db.get(Recommendation, sid)
    assert row.subject_person_id is None  # only a commendation names a person

    as_user(client, "client@sprpta.test")
    for status, shown in [
        (RecommendationStatus.UNDER_CONSIDERATION, (3, "Under consideration", "open")),
        (RecommendationStatus.ACCEPTED_IMPLEMENTED, (4, "Accepted", "accepted")),
        (RecommendationStatus.DECLINED, (4, "Closed", "closed")),
    ]:
        db.expire_all()
        row = db.get(Recommendation, sid)
        row.status = status
        db.commit()
        body = client.get(f"{CP}/{sid}").json()
        assert (body["step"], body["status_label"], body["outcome"]) == shown


def test_level_one_rejects_with_a_reason_and_the_complainant_sees_it_closed(client, db, world):
    sid = client.post(CP, json=improvement()).json()["id"]
    as_user(client, "office@sprpta.test")
    assert client.post(f"{L1}/{sid}/reject", json={"reason": " "}).status_code == 422
    assert client.post(f"{L1}/{sid}/reject", json={"reason": "Advertising, not a suggestion."}).status_code == 204
    assert client.get(L1).json() == []
    audit = db.scalar(select(AuditLog).where(AuditLog.action == "recommendation.reject_portal"))
    assert (audit.actor_user_id, audit.reason) == (world.l1.id, "Advertising, not a suggestion.")

    as_user(client, "client@sprpta.test")
    body = client.get(f"{CP}/{sid}").json()
    assert (body["step"], body["status_label"], body["outcome"], body["can_delete"]) == (
        4, "Closed (not accepted)", "not_accepted", False,
    )
    as_user(client, "officer@sprpta.test")
    assert client.get(L2).json()["total"] == 0


def test_the_complainant_deletes_a_waiting_suggestion_and_cannot_see_others(client, db, world):
    sid = client.post(CP, json=improvement()).json()["id"]
    make_complainant(db, "other@sprpta.test")
    as_user(client, "other@sprpta.test")
    assert client.get(f"{CP}/{sid}").status_code == 404
    assert client.delete(f"{CP}/{sid}").status_code == 404
    assert client.get(CP).json() == []

    as_user(client, "client@sprpta.test")
    assert client.delete(f"{CP}/{sid}").status_code == 204
    assert client.get(CP).json() == []
    assert db.get(Recommendation, sid).withdrawn_at is not None  # kept, only marked
    as_user(client, "office@sprpta.test")
    assert client.get(L1).json() == []


def test_one_account_cannot_flood_the_queue(client, db, world):
    for _ in range(WAITING_LIMIT):
        assert client.post(CP, json=improvement()).status_code == 201
    flooded = client.post(CP, json=improvement())
    assert flooded.status_code == 429 and flooded.json()["detail"]["code"] == "too_many_waiting"
