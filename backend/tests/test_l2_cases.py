from datetime import datetime, timedelta
from itertools import count
from unittest.mock import patch

import pytest
from sqlalchemy import select, text

from app.core.config import settings
from app.core.enums import ComplaintStatus, PersonType, PlaceKind, RecommendationType, VehicleType
from app.core.roles import UserRole
from app.core.timezone import LOCAL
from app.models import (
    Area,
    AuditLog,
    CaseDecision,
    Complaint,
    ComplaintAttachment,
    ComplaintCategory,
    ComplaintMedium,
    Person,
    Recommendation,
    RouteStand,
    Severity,
    SolutionDocument,
    Vehicle,
)
from app.services import l2_case_service
from tests.conftest import make_user, sign_in, target_id

URL = "/api/l2/cases"
NUMBERS = count(1)


class Setup:
    """Two areas, the Galle officer (signed in) and the lists a forwarded case needs."""


@pytest.fixture
def area(db, client, galle, tmp_path, monkeypatch) -> Setup:
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    s = Setup()
    s.tmp = tmp_path
    s.galle = galle
    s.matara = Area(name="Matara")
    db.add(s.matara)
    db.flush()
    s.officer = make_user(db, "gihan@sprpta.test", UserRole.L2, area_id=galle.id, full_name="Gihan Samaraweera")
    s.l1 = make_user(db, "office@sprpta.test", UserRole.L1, full_name="Office Staff")
    s.medium = ComplaintMedium(name="WhatsApp")
    s.category = ComplaintCategory(name="Reckless driving")
    s.critical = Severity(name="Critical", rank=1, forward_days=0, decide_days=1, close_days=3, rating_weight=8)
    s.low = Severity(name="Low", rank=4, forward_days=3, decide_days=14, close_days=30, rating_weight=1)
    owner = Person(full_name="Nimal Perera", person_type=PersonType.OWNER)
    s.route = RouteStand(kind=PlaceKind.ROUTE, name="Galle - Matara", area_id=galle.id)
    db.add_all([s.medium, s.category, s.critical, s.low, owner, s.route])
    db.flush()
    s.bus = Vehicle(vehicle_number="SP NB-2345", vehicle_type=VehicleType.BUS, registered_area_id=galle.id, owner_person_id=owner.id)
    s.other_bus = Vehicle(vehicle_number="SP NC-1111", vehicle_type=VehicleType.BUS, registered_area_id=s.matara.id)
    db.add_all([s.bus, s.other_bus])
    db.commit()
    sign_in(client, "gihan@sprpta.test")
    return s


def forwarded(db, s: Setup, *, severity=None, area=None, vehicle=None, age=timedelta(hours=1), **changes) -> Complaint:
    """A case as Level 1 leaves it: complete, with a reference number, forwarded to the area's officer."""
    registered = datetime.now(LOCAL) - age
    vehicle = vehicle or s.bus
    fields = dict(
        reference_number=f"SPRPTA-2026-{next(NUMBERS):06d}",
        status=ComplaintStatus.FORWARDED,
        entered_by_user_id=s.l1.id,
        medium_id=s.medium.id,
        complainant_name="Kamala Fernando",
        contact_phone="0771234567",
        complaint_date=registered.date(),
        target_type_id=target_id(db, "driver"),
        subject="Reckless overtaking",
        description="Overtook on a blind bend.",
        category_id=s.category.id,
        severity_id=(severity or s.low).id,
        vehicle_number_entered=vehicle.vehicle_number,
        vehicle_id=vehicle.id,
        route_stand_id=s.route.id,
        area_id=(area or s.galle).id,
        assigned_l2_user_id=s.officer.id,
        registered_at=registered,
        forwarded_at=registered,
    )
    c = Complaint(**{**fields, **changes})
    db.add(c)
    db.commit()
    return c


def error_code(response) -> str:
    return response.json()["detail"]["code"]


def decide(client, case_id: int, **changes):
    body = {"action": "suspension", "outcome": "substantiated", "reasoning": "A safety risk to other road users."}
    return client.put(f"{URL}/{case_id}/decision", json={**body, **changes})


# ---------------------------------------------------------------- access


def test_only_area_officers_may_use_the_case_api(client, db, area):
    client.post("/api/auth/logout")
    assert client.get(URL).status_code == 401
    sign_in(client, "office@sprpta.test")
    assert client.get(URL).status_code == 403
    assert client.get("/api/l2/dashboard").status_code == 403
    assert client.get("/api/l2/recommendations").status_code == 403


def test_an_officer_sees_only_routed_cases_of_their_own_area(client, db, area):
    mine = forwarded(db, area)
    other = forwarded(db, area, area=area.matara, vehicle=area.other_bus)
    draft = Complaint(status=ComplaintStatus.DRAFT, entered_by_user_id=area.l1.id, area_id=area.galle.id)
    db.add(draft)
    db.commit()

    page = client.get(URL).json()
    assert [row["id"] for row in page["items"]] == [mine.id]
    assert page["counts"]["forwarded"] == 1 and page["counts"]["all"] == 1
    assert client.get(f"{URL}/{other.id}").status_code == 404
    assert client.get(f"{URL}/{draft.id}").status_code == 404


def replace_officer(client, db, s: Setup):
    """Galle's officer leaves and a new one takes over the area (signed in afterwards)."""
    s.officer.is_active = False
    db.commit()
    s.successor = make_user(db, "nadeesha@sprpta.test", UserRole.L2, area_id=s.galle.id, full_name="Nadeesha Perera")
    client.post("/api/auth/logout")
    sign_in(client, "nadeesha@sprpta.test")


def test_a_replacement_officer_takes_over_the_predecessors_cases(client, db, area):
    open_case = forwarded(db, area, age=timedelta(hours=3))
    in_progress = forwarded(db, area, age=timedelta(hours=2))
    assert client.post(f"{URL}/{in_progress.id}/review").status_code == 200
    assert decide(client, in_progress.id).status_code == 200  # the predecessor's draft decision
    other_area = forwarded(db, area, area=area.matara, vehicle=area.other_bus)

    replace_officer(client, db, area)

    page = client.get(URL).json()
    assert sorted(row["id"] for row in page["items"]) == sorted([open_case.id, in_progress.id])
    assert client.get(f"{URL}/{other_area.id}").status_code == 404  # still only their own area
    assert client.get("/api/l2/dashboard").status_code == 200
    detail = client.get(f"{URL}/{in_progress.id}").json()
    assert detail["decision"]["action"] == "suspension"
    assert [row["id"] for row in detail["earlier"]] == [open_case.id]

    # They carry on where the predecessor stopped, and the record shows who did what.
    assert decide(client, in_progress.id, action="warning", reasoning="Changed after a fresh review.").status_code == 200
    db.expire_all()
    decision = db.scalar(select(CaseDecision).where(CaseDecision.complaint_id == in_progress.id))
    assert decision.decided_by_user_id == area.successor.id
    assert db.get(Complaint, in_progress.id).assigned_l2_user_id == area.officer.id  # forwarded-to stays as history
    body = {"summary": "Reckless overtaking.", "solution_details": "Warn the driver."}
    assert client.post(f"{URL}/{in_progress.id}/solution-document", json=body).status_code == 201


def test_a_replacement_officer_can_ask_for_suggestions_on_inherited_cases(client, db, area):
    case = forwarded(db, area)
    replace_officer(client, db, area)
    answer = {"status": "no_relevant_clause", "suggestion_id": 1, "suggestion": None, "citations": []}
    with patch("app.api.routes.l2_cases.policy_rag.request_suggestion", return_value=answer) as generate:
        assert client.post(f"{URL}/{case.id}/suggestion-demo").status_code == 200
    assert generate.call_args.args[1] == area.successor.id


def test_level_one_sees_the_areas_current_officer(client, db, area):
    from app.services import complaint_intake_service, complaint_list_service

    case = forwarded(db, area)
    assert complaint_list_service.find_by_reference(db, case.reference_number).forwarded_to == "Gihan Samaraweera"
    replace_officer(client, db, area)
    assert complaint_list_service.find_by_reference(db, case.reference_number).forwarded_to == "Nadeesha Perera"
    assert complaint_intake_service._out(db, case).assigned_l2_name == "Nadeesha Perera"
    area.successor.is_active = False  # no officer in the area for now
    db.commit()
    assert complaint_list_service.find_by_reference(db, case.reference_number).forwarded_to is None
    assert complaint_intake_service._out(db, case).assigned_l2_name is None


def _policy_pdf(clause_text: str) -> bytes:
    """Three pages; the clause is on page 2, after an unrelated rule that shares its first words."""
    import pymupdf

    with pymupdf.open() as pdf:
        for number in (1, 2, 3):
            page = pdf.new_page()
            if number == 2:
                page.insert_text((50, 80), "The operator should keep the bus clean.")
                page.insert_text((50, 110), clause_text)
        return pdf.tobytes()


def _active_policy(db, clause_text):
    """One active, approved policy version with a single clause whose embedding is the unit vector e1 (needs ai_tables)."""
    version_id = db.execute(text("""
        INSERT INTO rag_local_versions (document_key, version_label, filename, pdf_bytes, page_count, approved, status)
        VALUES ('fictional-route', 'v1', 'policy.pdf', :pdf, 3, true, 'active') RETURNING id
        """), {"pdf": _policy_pdf(clause_text)}).scalar_one()
    db.execute(text("""
        INSERT INTO rag_local_clauses (version_id, position, ref, page_start, page_end, clause_text, embedding)
        VALUES (:id, 1, 'DEMO-02', 2, 3, :text, CAST(:vector AS vector))
        """), {"id": version_id, "text": clause_text, "vector": str([1.0] + [0.0] * 1023)})
    db.commit()


def test_assigned_case_returns_a_cited_suggestion_and_records_it(client, db, area, ai_tables):
    clause_text = "The operator should display the route number."
    _active_policy(db, clause_text)
    complaint = forwarded(db, area, description="The bus did not show its service number. Call 0771234567.")
    assert sign_in(client, area.officer.login).status_code == 200
    sent = {}

    def fake_chat(messages, schema, deadline):
        sent["prompt"] = messages[-1]["content"]
        return {"suggestion": "Check whether the route number was displayed.", "cited": ["C1"],
                "reasons": ["The clause requires the route number (C1) to be displayed."]}

    with patch("app.services.ai_adapter.embed", return_value=[[1.0] + [0.0] * 1023]),             patch("app.services.ai_adapter.chat_json", side_effect=fake_chat):
        response = client.post(f"{URL}/{complaint.id}/suggestion-demo")
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "succeeded"
    version_id = db.execute(text("SELECT id FROM rag_local_versions")).scalar_one()
    assert result["citations"] == [{
        "version_id": version_id, "position": 1, "ref": "DEMO-02", "document_key": "fictional-route",
        "version_label": "v1", "page_start": 2, "page_end": 3, "text": clause_text,
        "reason": "The clause requires the route number to be displayed.", "amounts": [],
    }]
    assert result["considered"] == []
    assert "0771234567" not in sent["prompt"] and "[phone]" in sent["prompt"]
    saved = db.execute(text("SELECT status, request_text FROM ai_suggestions")).one()
    assert saved.status == "succeeded" and "0771234567" not in saved.request_text
    assert db.execute(text("SELECT count(*) FROM ai_suggestion_clauses WHERE cited")).scalar_one() == 1
    outcome = db.scalar(select(AuditLog).where(AuditLog.action == "complaint.ai_suggestion"))
    assert outcome.complaint_id == complaint.id and outcome.actor_user_id == area.officer.id

    assert db.execute(text("SELECT reason FROM ai_suggestion_clauses")).scalar_one() == result["citations"][0]["reason"]

    clause_path = f"/api/l2/policies/{version_id}/clauses/1"
    pdf = client.get(clause_path + "/pdf")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert pdf.headers["content-disposition"].startswith("inline")
    import pymupdf

    with pymupdf.open(stream=pdf.content, filetype="pdf") as marked:
        first, second = marked[0], marked[1]  # keep the pages alive while their notes are read
        notes = [note.rect for note in second.annots()]
        assert len(notes) == 1 and not list(first.annots())
        # only the clause is marked, not the rule above it that also starts with "The operator should"
        assert second.get_textbox(notes[0]).strip().startswith("The operator should display")
    preview = client.get(clause_path + "/preview?page=2")
    assert preview.status_code == 200 and preview.content.startswith(b"\x89PNG")
    assert client.get(clause_path + "/preview?page=1").status_code == 404  # the clause is on pages 2-3
    assert client.get(f"/api/l2/policies/{version_id}/clauses/2/pdf").status_code == 404

    helpful = f"{URL}/{complaint.id}/suggestion-demo/{result['suggestion_id']}/clauses/{version_id}/1/helpful"
    assert client.put(helpful, json={"helpful": True}).status_code == 200
    assert db.execute(text("SELECT helpful FROM ai_suggestion_clauses")).scalar_one() is True
    assert client.put(helpful.replace("/1/helpful", "/2/helpful"), json={"helpful": True}).status_code == 404

    with patch("app.services.ai_adapter.embed", return_value=[[1.0] + [0.0] * 1023]):
        found = client.post("/api/l2/policies/search", json={"query": "route number not shown"})
    assert found.status_code == 200 and [c["ref"] for c in found.json()["clauses"]] == ["DEMO-02"]
    assert client.post("/api/l2/policies/search", json={"query": "ab"}).status_code == 422

    followed_path = f"{URL}/{complaint.id}/suggestion-demo/{result['suggestion_id']}/followed"
    assert client.put(followed_path, json={"followed": True}).status_code == 200
    assert db.execute(text("SELECT followed FROM ai_suggestions")).scalar_one() is True
    assert client.put(f"{URL}/{complaint.id}/suggestion-demo/999999/followed", json={"followed": True}).status_code == 404

    l3_path = f"/api/l3/cases/{complaint.id}/suggestion-demo"
    assert client.post(l3_path).status_code == 403
    chairman = make_user(db, "rag-chairman@sprpta.test", UserRole.L3)
    assert sign_in(client, chairman.login).status_code == 200
    assert client.post(l3_path).status_code == 404
    assert sign_in(client, area.officer.login).status_code == 200
    escalated = client.post(f"{URL}/{complaint.id}/escalate", json={"reason": "Refer for further review."})
    assert escalated.status_code == 200, escalated.text
    assert sign_in(client, chairman.login).status_code == 200
    with patch("app.services.ai_adapter.embed", return_value=[[1.0] + [0.0] * 1023]),             patch("app.services.ai_adapter.chat_json", side_effect=fake_chat):
        l3_result = client.post(l3_path)
    assert l3_result.status_code == 200, l3_result.text
    assert l3_result.json()["citations"] == result["citations"]
    assert client.get(f"/api/l3/policies/{version_id}/clauses/1/pdf").status_code == 200
    # only the officer who asked for a suggestion says whether its clauses helped
    assert client.put(helpful.replace("/api/l2/", "/api/l3/"), json={"helpful": False}).status_code == 404
    # the chairman did not ask for the officer's suggestion, so cannot answer for them
    assert client.put(
        f"/api/l3/cases/{complaint.id}/suggestion-demo/{result['suggestion_id']}/followed", json={"followed": False},
    ).status_code == 404
    assert db.execute(text("SELECT followed FROM ai_suggestions WHERE id = :id"), {"id": result["suggestion_id"]}).scalar_one() is True


def test_no_relevant_clause_and_ai_failures_are_reported_plainly(client, db, area, ai_tables):
    from app.services.ai_adapter import AiTimeout, AiUnavailable

    _active_policy(db, "The operator should display the route number.")
    complaint = forwarded(db, area, description="I left my umbrella behind.")
    assert sign_in(client, area.officer.login).status_code == 200
    path = f"{URL}/{complaint.id}/suggestion-demo"

    with patch("app.services.ai_adapter.embed", return_value=[[0.0, 1.0] + [0.0] * 1022]):
        unrelated = client.post(path)  # similarity 0 is under the threshold: the model is never asked
    assert unrelated.status_code == 200 and unrelated.json()["status"] == "no_relevant_clause"
    assert unrelated.json()["suggestion"] is None and unrelated.json()["citations"] == []

    with patch("app.services.ai_adapter.embed", return_value=[[1.0] + [0.0] * 1023]),             patch("app.services.ai_adapter.chat_json", return_value={"suggestion": "", "cited": []}):
        declined = client.post(path)  # the clause was close but the model judged it not to apply
    assert declined.json()["status"] == "no_relevant_clause"
    assert [c["ref"] for c in declined.json()["considered"]] == ["DEMO-02"]  # still shown as checked

    with patch("app.services.ai_adapter.embed", side_effect=AiUnavailable("down")):
        assert client.post(path).status_code == 503
    with patch("app.services.ai_adapter.embed", side_effect=AiTimeout("slow")):
        assert client.post(path).status_code == 504
    with patch("app.services.ai_adapter.embed", return_value=[[1.0] + [0.0] * 1023]),             patch("app.services.ai_adapter.chat_json", return_value={"suggestion": "x", "cited": ["C9"]}):
        assert client.post(path).status_code == 503  # a citation that was never retrieved is rejected


def test_suggestions_are_rate_limited_per_officer(client, db, area, ai_tables):
    _active_policy(db, "The operator should display the route number.")
    complaint = forwarded(db, area, description="I left my umbrella behind.")
    assert sign_in(client, area.officer.login).status_code == 200
    path = f"{URL}/{complaint.id}/suggestion-demo"
    with patch("app.services.ai_adapter.embed", return_value=[[0.0, 1.0] + [0.0] * 1022]):
        statuses = [client.post(path).status_code for _ in range(settings.ai_requests_per_minute + 1)]
    assert statuses == [200] * settings.ai_requests_per_minute + [429]


# ---------------------------------------------------------------- the list


def test_a_case_past_its_decide_by_target_is_flagged_overdue(client, db, area):
    late = forwarded(db, area, severity=area.critical, age=timedelta(days=2))
    on_time = forwarded(db, area, severity=area.low, age=timedelta(days=2))

    page = client.get(URL).json()
    assert [row["id"] for row in page["items"]] == [late.id, on_time.id]  # overdue first
    assert page["items"][0]["overdue"] is True and page["items"][0]["due_kind"] == "decide"
    assert page["items"][1]["overdue"] is False
    assert page["counts"]["overdue"] == 1
    assert [row["id"] for row in client.get(URL, params={"status": "overdue"}).json()["items"]] == [late.id]


def test_the_list_filters_by_severity_and_searches_reference_subject_and_vehicle(client, db, area):
    critical = forwarded(db, area, severity=area.critical, subject="Assault at the stand")
    forwarded(db, area, subject="Dirty shelter")
    assert [r["id"] for r in client.get(URL, params={"severity": "critical"}).json()["items"]] == [critical.id]
    assert [r["id"] for r in client.get(URL, params={"search": "assault"}).json()["items"]] == [critical.id]
    assert client.get(URL, params={"search": critical.reference_number}).json()["total"] == 1
    assert client.get(URL, params={"search": "nb-2345"}).json()["total"] == 2


# ---------------------------------------------------------------- reviewing and deciding


def test_opening_a_forwarded_case_moves_it_to_under_review_once(client, db, area):
    case = forwarded(db, area)
    detail = client.get(f"{URL}/{case.id}").json()
    assert detail["status"] == "forwarded"  # reading alone changes nothing
    assert detail["has_contact"] is True and "contact_phone" not in detail

    assert client.post(f"{URL}/{case.id}/review").json()["status"] == "under_review"
    assert client.post(f"{URL}/{case.id}/review").json()["status"] == "under_review"
    moves = db.scalars(select(AuditLog).where(AuditLog.complaint_id == case.id, AuditLog.action == "complaint.review")).all()
    assert len(moves) == 1 and moves[0].to_status == ComplaintStatus.UNDER_REVIEW


def test_a_decision_can_be_changed_until_the_solution_document_is_made(client, db, area):
    case = forwarded(db, area)
    assert decide(client, case.id).status_code == 200
    changed = decide(client, case.id, action="warning", outcome="partly_substantiated").json()
    assert changed["status"] == "under_review"
    assert changed["decision"]["action"] == "warning" and changed["decision"]["decided_by"] == "Gihan Samaraweera"
    assert decide(client, case.id, reasoning="   ").status_code == 422


def test_the_solution_document_needs_a_decision_and_moves_the_case_on(client, db, area):
    case = forwarded(db, area)
    body = {"summary": "Reckless overtaking near Galle fort.", "solution_details": "Suspend the driver for 3 days."}
    assert error_code(client.post(f"{URL}/{case.id}/solution-document", json=body)) == "no_decision"

    decide(client, case.id)
    made = client.post(f"{URL}/{case.id}/solution-document", json=body)
    assert made.status_code == 201, made.text
    detail = made.json()
    assert detail["status"] == "awaiting_implementation" and detail["due_kind"] == "close"
    assert detail["solution_document"]["verdict_text"] == "Suspension. The complaint is substantiated."

    stored = db.scalar(select(SolutionDocument).where(SolutionDocument.complaint_id == case.id))
    assert (area.tmp / stored.pdf_path).read_bytes().startswith(b"%PDF-")
    pdf = client.get(f"{URL}/{case.id}/solution-document")
    assert pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf"
    assert db.scalar(select(AuditLog.id).where(AuditLog.action == "solution_document.view")) is not None

    assert error_code(decide(client, case.id)) == "not_deciding"
    assert error_code(client.post(f"{URL}/{case.id}/solution-document", json=body)) == "not_deciding"


# ---------------------------------------------------------------- escalating


def test_escalating_needs_a_reason_and_ends_the_officers_part(client, db, area):
    case = forwarded(db, area)
    assert client.post(f"{URL}/{case.id}/escalate", json={"reason": " "}).status_code == 422
    escalated = client.post(f"{URL}/{case.id}/escalate", json={"reason": "Legal action is beyond my powers."}).json()
    assert escalated["status"] == "escalated"
    assert escalated["escalation"]["reason"] == "Legal action is beyond my powers."
    assert escalated["due_kind"] is None and escalated["overdue"] is False
    assert error_code(decide(client, case.id)) == "not_deciding"


def test_escalating_withdraws_a_draft_decision_and_keeps_it_in_the_audit_trail(client, db, area):
    case = forwarded(db, area)
    decide(client, case.id, reasoning="First thought.")
    escalated = client.post(f"{URL}/{case.id}/escalate", json={"reason": "Beyond my powers."}).json()
    assert escalated["status"] == "escalated" and escalated["decision"] is None
    row = db.scalar(select(AuditLog).where(AuditLog.complaint_id == case.id, AuditLog.action == "complaint.escalate"))
    assert row.from_status == ComplaintStatus.UNDER_REVIEW
    assert row.details["withdrawn_decision"]["reasoning"] == "First thought."


def test_a_case_level_three_decided_carries_no_target_for_level_two(client, db, area):
    case = forwarded(db, area, severity=area.critical, age=timedelta(days=5))
    client.post(f"{URL}/{case.id}/escalate", json={"reason": "Beyond my powers."})
    db.refresh(case)
    case.status = ComplaintStatus.AWAITING_IMPLEMENTATION  # as Level 3 leaves it after its own decision
    db.commit()
    detail = client.get(f"{URL}/{case.id}").json()
    assert detail["due_kind"] is None and detail["overdue"] is False
    assert detail["escalation"] is not None


def test_escalating_an_unopened_case_passes_through_under_review(client, db, area):
    case = forwarded(db, area)
    client.post(f"{URL}/{case.id}/escalate", json={"reason": "Beyond my powers."})
    moves = db.scalars(
        select(AuditLog.to_status).where(AuditLog.complaint_id == case.id).order_by(AuditLog.id)
    ).all()
    assert moves == [ComplaintStatus.UNDER_REVIEW, ComplaintStatus.ESCALATED]


# ---------------------------------------------------------------- dashboard and recommendations


def test_the_dashboard_counts_the_area_and_points_at_the_most_urgent_case(client, db, area):
    late = forwarded(db, area, severity=area.critical, age=timedelta(days=2))
    forwarded(db, area)
    forwarded(db, area, area=area.matara, vehicle=area.other_bus)

    board = client.get("/api/l2/dashboard").json()
    assert board["counts"]["forwarded"] == 2 and board["counts"]["overdue"] == 1
    assert board["urgent"] == 1 and board["next_case_id"] == late.id
    assert [row["id"] for row in board["overdue"]] == [late.id]
    assert [t["severity"] for t in board["targets"]] == ["critical", "low"]


def test_recommendations_are_read_only_and_filterable(client, db, area):
    db.add_all(
        [
            Recommendation(recommendation_type=RecommendationType.IMPROVEMENT, title="Shaded benches", details="At the stand.", entered_by_user_id=area.l1.id),
            Recommendation(recommendation_type=RecommendationType.COMMENDATION, title="Helpful conductor", details="Helped a wheelchair user.", entered_by_user_id=area.l1.id),
        ]
    )
    db.commit()
    page = client.get("/api/l2/recommendations", params={"type": "commendation"}).json()
    assert [r["title"] for r in page["items"]] == ["Helpful conductor"] and page["counts"]["new"] == 1
    detail = client.get(f"/api/l2/recommendations/{page['items'][0]['id']}").json()
    assert detail["entered_by"] == "Office Staff" and detail["details"] == "Helped a wheelchair user."
    assert client.put(f"/api/l2/recommendations/{detail['id']}", json={"status": "acknowledged"}).status_code == 405


def test_recommendations_can_be_found_by_the_commended_person(client, db, area):
    person = Person(full_name="Sunil Jayasena", person_type=PersonType.CONDUCTOR)
    db.add(person)
    db.flush()
    db.add(
        Recommendation(
            recommendation_type=RecommendationType.COMMENDATION, title="Very kind", details="Helped an old man.",
            subject_person_id=person.id, entered_by_user_id=area.l1.id,
        )
    )
    db.commit()
    page = client.get("/api/l2/recommendations", params={"search": "jayasena"}).json()
    assert [r["title"] for r in page["items"]] == ["Very kind"]


def test_the_dashboard_shows_the_areas_categories_and_outcomes(client, db, area):
    decided = forwarded(db, area)
    forwarded(db, area)
    forwarded(db, area, area=area.matara, vehicle=area.other_bus)
    decide(client, decided.id, outcome="partly_substantiated")
    client.post(f"{URL}/{decided.id}/solution-document", json={"summary": "s", "solution_details": "d"})

    stats = client.get("/api/l2/dashboard").json()["statistics"]
    assert stats["cases"] == 2
    assert stats["categories"] == [{"name": "Reckless driving", "count": 2}]
    assert stats["outcomes"] == {"partly_substantiated": 1}


# ---------------------------------------------------------------- access and isolation


@pytest.mark.parametrize("role", [UserRole.L1, UserRole.L3, UserRole.ADMIN, UserRole.IMPLEMENTING_STAFF])
def test_no_other_role_can_reach_any_level_two_route(client, db, area, role):
    case = forwarded(db, area)
    client.post("/api/auth/logout")
    make_user(db, f"{role.value}@sprpta.test", role)
    sign_in(client, f"{role.value}@sprpta.test")
    calls = [
        ("get", URL), ("get", f"{URL}/{case.id}"), ("post", f"{URL}/{case.id}/review"),
        ("put", f"{URL}/{case.id}/decision"), ("post", f"{URL}/{case.id}/solution-document"),
        ("get", f"{URL}/{case.id}/solution-document"), ("post", f"{URL}/{case.id}/escalate"),
        ("get", f"{URL}/{case.id}/attachments/1"), ("get", "/api/l2/dashboard"),
        ("get", "/api/l2/recommendations"), ("get", "/api/l2/recommendations/1"),
    ]
    for method, url in calls:
        body = {"json": {}} if method in ("post", "put") else {}
        assert getattr(client, method)(url, **body).status_code == 403, (method, url)


def test_another_areas_officer_cannot_reach_or_change_a_case(client, db, area):
    case = forwarded(db, area)
    (area.tmp / "x.pdf").write_bytes(b"%PDF-1")
    attachment = ComplaintAttachment(
        complaint_id=case.id, file_name="x.pdf", storage_path="x.pdf", mime_type="application/pdf", size_bytes=6,
        uploaded_by_user_id=area.l1.id,
    )
    db.add(attachment)
    db.commit()
    client.post("/api/auth/logout")
    make_user(db, "shamila@sprpta.test", UserRole.L2, area_id=area.matara.id)
    sign_in(client, "shamila@sprpta.test")

    doc = {"summary": "s", "solution_details": "d"}
    attempts = [
        ("get", f"{URL}/{case.id}", {}),
        ("post", f"{URL}/{case.id}/review", {}),
        ("put", f"{URL}/{case.id}/decision", {"json": {"action": "fine", "outcome": "substantiated", "reasoning": "x"}}),
        ("post", f"{URL}/{case.id}/solution-document", {"json": doc}),
        ("get", f"{URL}/{case.id}/solution-document", {}),
        ("post", f"{URL}/{case.id}/escalate", {"json": {"reason": "x"}}),
        ("get", f"{URL}/{case.id}/attachments/{attachment.id}", {}),
    ]
    for method, url, kwargs in attempts:
        assert getattr(client, method)(url, **kwargs).status_code == 404, (method, url)
    db.refresh(case)
    assert case.status == ComplaintStatus.FORWARDED
    assert client.get(URL).json()["total"] == 0


# ---------------------------------------------------------------- overdue, decided cases and severities


def test_decide_by_ends_with_the_solution_document_not_the_draft_decision(client, db, area):
    case = forwarded(db, area, severity=area.critical, age=timedelta(days=2))  # past decide-by (1 day), inside close-by (3)
    decide(client, case.id)
    detail = client.get(f"{URL}/{case.id}").json()
    assert detail["overdue"] is True and detail["due_kind"] == "decide"  # a draft decision does not stop the clock

    client.post(f"{URL}/{case.id}/solution-document", json={"summary": "s", "solution_details": "d"})
    detail = client.get(f"{URL}/{case.id}").json()
    assert detail["overdue"] is False and detail["due_kind"] == "close"
    board = client.get("/api/l2/dashboard").json()
    assert board["urgent"] == 0 and board["next_case_id"] is None and board["overdue"] == []
    assert board["decided_today"] == 1 and board["average_decide_days"] == 2.0
    assert client.get(URL, params={"status": "overdue"}).json()["total"] == 0


def test_changing_a_decision_does_not_count_as_deciding_another_case(client, db, area):
    case = forwarded(db, area)
    decide(client, case.id)
    decide(client, case.id, action="warning")
    db.refresh(case)
    assert case.decided_at is None
    assert client.get("/api/l2/dashboard").json()["decided_today"] == 0


def test_severity_comes_from_the_rank_so_a_renamed_severity_still_works(client, db, area):
    area.critical.name = "Very urgent"
    db.commit()
    case = forwarded(db, area, severity=area.critical)
    assert client.get(f"{URL}/{case.id}").json()["severity"] == "critical"
    assert [r["id"] for r in client.get(URL, params={"severity": "critical"}).json()["items"]] == [case.id]
    assert client.get("/api/l2/dashboard").json()["targets"][0]["severity"] == "critical"


# ---------------------------------------------------------------- what the case shows


def test_earlier_cases_include_other_areas_as_summaries(client, db, area):
    person = Person(full_name="Kasun", person_type=PersonType.DRIVER)
    db.add(person)
    db.flush()
    old = timedelta(days=30)
    routed = forwarded(db, area, subject_person_id=person.id, age=old)
    elsewhere = forwarded(db, area, area=area.matara, vehicle=area.other_bus, subject_person_id=person.id, age=old)
    rejected = forwarded(
        db, area, status=ComplaintStatus.REJECTED, rejection_type="invalid", rejection_reason="spam", age=old
    )
    incomplete = forwarded(db, area, status=ComplaintStatus.INCOMPLETE, age=old)
    current = forwarded(db, area, subject_person_id=person.id)

    earlier = client.get(f"{URL}/{current.id}").json()["earlier"]
    assert {e["id"]: (e["own_area"], e["area"]) for e in earlier} == {
        routed.id: (True, "Galle"),
        elsewhere.id: (False, "Matara"),
    }
    shown = {e["reference_number"] for e in earlier}
    assert not shown & {rejected.reference_number, incomplete.reference_number}
    assert client.get(f"{URL}/{elsewhere.id}").status_code == 404  # listed, but still not open to this officer


def test_the_case_shows_the_level_one_details_level_two_needs(client, db, area):
    case = forwarded(
        db, area, complainant_type="passenger", incident_time=datetime.now(LOCAL).time().replace(microsecond=0),
        bus_verification="verified",
    )
    detail = client.get(f"{URL}/{case.id}").json()
    assert detail["complainant_type"] == "passenger" and detail["bus_verification"] == "verified"
    assert detail["incident_time"] is not None
    assert detail["driver_on_duty"] is None  # no trip was selected


def test_changing_a_decision_keeps_the_previous_values_in_the_audit_trail(client, db, area):
    case = forwarded(db, area)
    decide(client, case.id, reasoning="First thought.")
    decide(client, case.id, action="warning", reasoning="Second thought.")
    rows = db.scalars(
        select(AuditLog).where(AuditLog.complaint_id == case.id, AuditLog.action.like("decision.%")).order_by(AuditLog.id)
    ).all()
    assert [r.action for r in rows] == ["decision.create", "decision.update"]
    assert rows[0].details["previous"] is None
    assert rows[1].details["previous"] == {"action": "suspension", "outcome": "substantiated", "reasoning": "First thought."}
    assert rows[1].details["new"]["action"] == "warning" and rows[1].details["new"]["reasoning"] == "Second thought."


# ---------------------------------------------------------------- files


def test_attachments_open_only_for_their_own_case_and_are_never_sniffed(client, db, area):
    case, other = forwarded(db, area), forwarded(db, area)
    (area.tmp / "a.pdf").write_bytes(b"%PDF-1.4 hi")

    def attachment(**changes) -> ComplaintAttachment:
        return ComplaintAttachment(
            complaint_id=case.id, file_name="a.pdf", storage_path="a.pdf", mime_type="application/pdf", size_bytes=11,
            uploaded_by_user_id=area.l1.id, **changes,
        )

    shown, removed, lost = attachment(), attachment(removed_at=datetime.now(LOCAL)), attachment()
    lost.storage_path = "gone.pdf"
    db.add_all([shown, removed, lost])
    db.commit()

    opened = client.get(f"{URL}/{case.id}/attachments/{shown.id}")
    assert opened.status_code == 200 and opened.headers["x-content-type-options"] == "nosniff"
    assert client.get(f"{URL}/{case.id}/attachments/{removed.id}").status_code == 404
    assert client.get(f"{URL}/{other.id}/attachments/{shown.id}").status_code == 404
    assert error_code(client.get(f"{URL}/{case.id}/attachments/{lost.id}")) == "file_missing"
    detail = client.get(f"{URL}/{case.id}").json()
    assert [a["id"] for a in detail["attachments"]] == [shown.id, lost.id]

    views = db.scalars(select(AuditLog).where(AuditLog.action == "attachment.view")).all()
    assert [(v.entity_id, v.actor_user_id) for v in views] == [(shown.id, area.officer.id)]  # a missing file is not a view
    assert all(h["action"] != "attachment.view" for h in detail["history"])


def test_the_solution_document_handles_sinhala_tamil_emoji_and_long_text(client, db, area):
    texts = [
        {"summary": "බස් රථය අනතුරුදායකව ඉස්සර කළේය. பேருந்து வேகமாக சென்றது. 🚌", "solution_details": "සිංහල தமிழ் 🙂"},
        {"summary": "a" * 2000, "solution_details": "b" * 5000},
        {"summary": "word " * 390, "solution_details": ("line\n" * 900)[:5000]},
    ]
    for doc in texts:
        case = forwarded(db, area)
        decide(client, case.id)
        assert client.post(f"{URL}/{case.id}/solution-document", json=doc).status_code == 201
        assert client.get(f"{URL}/{case.id}/solution-document").content.startswith(b"%PDF-")


def test_a_failed_save_leaves_no_pdf_and_no_status_change(client, db, area, monkeypatch):
    case = forwarded(db, area)
    decide(client, case.id)

    def fail(*args, **kwargs):
        raise RuntimeError("database went away")

    monkeypatch.setattr(l2_case_service, "_move", fail)
    with pytest.raises(RuntimeError):
        client.post(f"{URL}/{case.id}/solution-document", json={"summary": "s", "solution_details": "d"})
    assert not list(area.tmp.glob("solution-documents/**/*.pdf"))
    db.expire_all()
    assert db.get(Complaint, case.id).status == ComplaintStatus.UNDER_REVIEW
    assert db.scalar(select(SolutionDocument.id).where(SolutionDocument.complaint_id == case.id)) is None
