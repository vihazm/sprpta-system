"""The Level 3 chairman: escalated cases, the dashboard and statistics (UC-L3-01, UC-L3-02, UI-L3-01 to 04)."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.enums import ComplaintStatus, MessageType
from app.core.roles import UserRole
from app.models import AuditLog, CaseDecision, Complaint, Escalation, ImplementationRecord, OutboundMessage, SolutionDocument
from tests.conftest import make_user, sign_in
from tests.test_l2_cases import area, decide, forwarded  # noqa: F401  (area is a fixture)

L2 = "/api/l2/cases"
L3 = "/api/l3/cases"
DOCUMENT = {"summary": "Reckless overtaking.", "solution_details": "Suspend the driver for 3 days."}


@pytest.fixture
def chair(db, area):
    area.chairman = make_user(db, "chairman@sprpta.test", UserRole.L3, full_name="Chairman Silva")
    return area


def escalate(client, case, reason="Legal action is beyond my powers."):
    """The area officer (signed in) escalates the case."""
    response = client.post(f"{L2}/{case.id}/escalate", json={"reason": reason})
    assert response.status_code == 200, response.text
    return case


def escalated_in_matara(db, s):
    """A Matara case escalated by a Matara officer, who is not the signed-in Galle one."""
    case = forwarded(db, s, area=s.matara, vehicle=s.other_bus)
    db.add(Escalation(complaint_id=case.id, escalated_by_user_id=s.officer.id, reason="From Matara."))
    case.status, case.escalated_at = ComplaintStatus.ESCALATED, case.registered_at
    db.commit()
    return case


def sign_in_as(client, login):
    client.post("/api/auth/logout")
    assert sign_in(client, login).status_code == 200


def as_chairman(client):
    sign_in_as(client, "chairman@sprpta.test")


def decide_and_document(client, case_id: int):
    assert client.put(f"{L3}/{case_id}/decision", json=decision_body()).status_code == 200
    return client.post(f"{L3}/{case_id}/solution-document", json=DOCUMENT)


def decision_body(**changes):
    return {"action": "suspension", "outcome": "substantiated", "reasoning": "A safety risk to other road users.", **changes}


# ---------------------------------------------------------------- access


def test_only_level_three_uses_the_chairman_api(client, db, chair):
    case = escalate(client, forwarded(db, chair))
    assert client.get(L3).status_code == 403  # the signed-in area officer
    assert client.get("/api/l3/dashboard").status_code == 403
    assert client.get("/api/l3/statistics").status_code == 403
    as_chairman(client)
    assert client.get(L3).status_code == 200
    assert client.get(f"{L2}/{case.id}").status_code == 403  # Level 3 does not use the area officer's API


def test_a_signed_out_visitor_gets_nothing(client, db, chair):
    client.post("/api/auth/logout")
    assert client.get(L3).status_code == 401
    assert client.get("/api/l3/dashboard").status_code == 401


# ---------------------------------------------------------------- the list


def test_the_list_holds_only_the_cases_escalated_to_level_three_from_any_area(client, db, chair):
    galle = escalate(client, forwarded(db, chair))
    not_escalated = forwarded(db, chair)
    matara = escalated_in_matara(db, chair)

    as_chairman(client)
    page = client.get(L3).json()
    assert {row["id"] for row in page["items"]} == {galle.id, matara.id}
    assert page["counts"] == {"waiting": 2, "decided": 0, "overdue": 0, "all": 2}
    row = next(r for r in page["items"] if r["id"] == galle.id)
    assert row["reason"] == "Legal action is beyond my powers." and row["escalated_by"] == "Gihan Samaraweera"
    assert row["area"] == "Galle" and row["openable"] is True and row["status"] == "escalated"
    assert client.get(f"{L3}/{not_escalated.id}").status_code == 404


def test_the_list_filters_by_view_severity_and_search(client, db, chair):
    urgent = escalate(client, forwarded(db, chair, severity=chair.critical, age=timedelta(days=5), subject="Assault"))
    calm = escalate(client, forwarded(db, chair, subject="Rude conductor"))
    as_chairman(client)

    assert [r["id"] for r in client.get(L3, params={"view": "overdue"}).json()["items"]] == [urgent.id]
    assert [r["id"] for r in client.get(L3, params={"severity": "low"}).json()["items"]] == [calm.id]
    assert [r["id"] for r in client.get(L3, params={"search": "rude"}).json()["items"]] == [calm.id]
    assert client.get(L3, params={"view": "decided"}).json()["items"] == []
    # the most urgent case comes first
    assert [r["id"] for r in client.get(L3).json()["items"]] == [urgent.id, calm.id]


def test_a_case_decided_by_level_three_moves_to_the_decided_view(client, db, chair):
    case = escalate(client, forwarded(db, chair))
    as_chairman(client)
    assert decide_and_document(client, case.id).status_code == 201
    counts = client.get(L3).json()["counts"]
    assert counts["waiting"] == 0 and counts["decided"] == 1
    row = client.get(L3, params={"view": "decided"}).json()["items"][0]
    assert row["id"] == case.id and row["status"] == "awaiting_implementation"


# ---------------------------------------------------------------- the workspace


def test_level_three_opens_an_escalated_case_with_the_reason_and_history(client, db, chair):
    case = escalated_in_matara(db, chair)
    as_chairman(client)
    detail = client.get(f"{L3}/{case.id}").json()
    assert detail["status"] == "escalated" and detail["area"] == "Matara"
    assert detail["escalation"]["reason"] == "From Matara."
    assert detail["due_kind"] == "decide"  # Level 3's own decide-by target


def test_a_case_that_is_overdue_for_level_three_is_flagged(client, db, chair):
    case = escalate(client, forwarded(db, chair, severity=chair.critical, age=timedelta(days=5)))
    as_chairman(client)
    detail = client.get(f"{L3}/{case.id}").json()
    assert detail["due_kind"] == "decide" and detail["overdue"] is True
    assert client.get(L3).json()["items"][0]["overdue"] is True


def test_level_three_decides_creates_the_document_and_approves_its_own_case(client, db, chair):
    case = escalate(client, forwarded(db, chair))
    as_chairman(client)

    created = decide_and_document(client, case.id)
    assert created.status_code == 201
    body = created.json()
    assert body["status"] == "awaiting_implementation"
    assert body["decision"]["decided_by"] == "Chairman Silva"
    assert body["solution_document"]["verdict_text"].startswith("Suspension")
    assert body["due_kind"] == "close"
    pdf = client.get(f"{L3}/{case.id}/solution-document")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")

    assert client.post(f"{L3}/{case.id}/approve").status_code == 409  # nothing to approve until the ground staff are done

    staff = make_user(db, "ground@sprpta.test", UserRole.IMPLEMENTING_STAFF, full_name="Sunil Fernando")
    sign_in_as(client, "ground@sprpta.test")
    assert client.post(f"/api/is/cases/{case.id}/done", json={"note": "Suspension served."}).status_code == 200
    as_chairman(client)

    closed = client.post(f"{L3}/{case.id}/approve")
    assert closed.status_code == 200 and closed.json()["status"] == "closed"
    db.expire_all()
    record = db.scalar(select(ImplementationRecord).where(ImplementationRecord.complaint_id == case.id))
    assert record.done_by_user_id == staff.id and record.approved_by_user_id == chair.chairman.id
    steps = {"decision.create", "solution_document.create", "implementation.approve"}
    actions = db.scalars(select(AuditLog.action).where(AuditLog.complaint_id == case.id).order_by(AuditLog.id)).all()
    assert [a for a in actions if a in steps] == ["decision.create", "solution_document.create", "implementation.approve"]
    assert db.get(Complaint, case.id).closed_at is not None
    sent = db.scalars(select(OutboundMessage.message_type).where(OutboundMessage.complaint_id == case.id)).all()
    assert set(sent) == {MessageType.DECIDED, MessageType.CLOSED}  # the complainant hears at the decision and at closing


def test_level_three_needs_a_decision_before_the_document_and_cannot_decide_twice(client, db, chair):
    case = escalate(client, forwarded(db, chair))
    as_chairman(client)
    assert client.post(f"{L3}/{case.id}/solution-document", json=DOCUMENT).status_code == 409
    assert client.put(f"{L3}/{case.id}/decision", json=decision_body()).status_code == 200
    assert client.put(f"{L3}/{case.id}/decision", json=decision_body(reasoning="On second thought.")).status_code == 200
    assert client.post(f"{L3}/{case.id}/solution-document", json=DOCUMENT).status_code == 201
    assert client.put(f"{L3}/{case.id}/decision", json=decision_body()).status_code == 409  # past the decision step
    assert db.scalar(select(SolutionDocument.id).where(SolutionDocument.complaint_id == case.id)) is not None
    assert len(db.scalars(select(CaseDecision).where(CaseDecision.complaint_id == case.id)).all()) == 1


def test_level_three_cannot_escalate_decide_or_approve_cases_that_are_not_its_own(client, db, chair):
    own_area = forwarded(db, chair)
    as_chairman(client)
    assert client.put(f"{L3}/{own_area.id}/decision", json=decision_body()).status_code == 404
    assert client.post(f"{L3}/{own_area.id}/approve").status_code == 404
    assert client.post(f"{L3}/{own_area.id}/escalate", json={"reason": "No."}).status_code in (404, 405)


def test_the_area_officer_cannot_decide_a_case_after_escalating_it(client, db, chair):
    case = escalate(client, forwarded(db, chair))
    assert decide(client, case.id).status_code == 409


# ---------------------------------------------------------------- dashboard


def test_the_dashboard_counts_every_area_and_lists_the_waiting_and_overdue_cases(client, db, chair):
    late = escalate(client, forwarded(db, chair, severity=chair.critical, age=timedelta(days=5)))
    escalate(client, forwarded(db, chair))
    forwarded(db, chair, area=chair.matara, vehicle=chair.other_bus, severity=chair.critical, age=timedelta(days=5))
    forwarded(db, chair, area=chair.matara, vehicle=chair.other_bus)

    as_chairman(client)
    board = client.get("/api/l3/dashboard").json()
    assert board["counts"]["escalated"] == 2 and board["counts"]["forwarded"] == 2 and board["counts"]["all"] == 4
    assert board["counts"]["overdue"] == 2 and board["overdue_at_level2"] == 1
    assert board["month"] == {"received": 4, "closed": 0, "overdue": 2}
    assert [c["id"] for c in board["escalated"]][0] == late.id
    flagged = {c["id"]: c["openable"] for c in board["overdue"]}
    assert flagged[late.id] is True and list(flagged.values()).count(False) == 1  # Level 2's case is shown, not opened
    assert board["activity"][0]["action"] == "complaint.escalate"
    assert board["recommendations"]["counts"]["all"] == 0


def test_the_dashboard_is_empty_when_nothing_has_been_registered(client, db, chair):
    as_chairman(client)
    board = client.get("/api/l3/dashboard").json()
    assert board["counts"]["all"] == 0 and board["escalated"] == [] and board["overdue"] == []


# ---------------------------------------------------------------- statistics


def test_statistics_count_level_threes_overdue_cases_and_give_a_row_per_area(client, db, chair):
    escalate(client, forwarded(db, chair, severity=chair.critical, age=timedelta(days=5)))
    forwarded(db, chair, area=chair.matara, vehicle=chair.other_bus)
    as_chairman(client)

    stats = client.get("/api/l3/statistics").json()
    assert stats["total"] == 2
    assert stats["overdue"] == {"total": 1, "awaiting_decision": 1, "awaiting_close": 0}
    teams = {t["area"]: t for t in stats["teams"]}
    assert teams["Galle"]["total"] == 1 and teams["Galle"]["overdue"] == 1
    assert teams["Matara"]["total"] == 1 and teams["Matara"]["overdue"] == 0

    only_matara = client.get("/api/l3/statistics", params={"area_id": chair.matara.id}).json()
    assert only_matara["total"] == 1 and [t["area"] for t in only_matara["teams"]] == ["Matara"]
    assert client.get("/api/l3/statistics", params={"date_from": "2026-12-31", "date_to": "2026-01-01"}).status_code == 422
