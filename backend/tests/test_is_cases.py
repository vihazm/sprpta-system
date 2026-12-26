"""The implementing (ground-level) staff portal, and the approval that closes the case (UC-IS-01 to UC-IS-03, UC-L2-08)."""

from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.rate_limit import case_searches
from app.core.enums import ComplaintStatus, MessageType
from app.core.roles import UserRole
from app.core.timezone import LOCAL
from app.models import AuditLog, ComplaintAttachment, ImplementationRecord, OutboundMessage, SolutionDocument
from tests.conftest import PASSWORD, make_user, sign_in
from tests.test_l2_cases import area, decide, forwarded  # noqa: F401  (area is a fixture)

L2 = "/api/l2/cases"
IS = "/api/is/cases"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


def to_implementation(client, db, s, **changes):
    """A case decided and given its solution document by the officer (who is signed in), so it awaits the ground staff."""
    case = forwarded(db, s, **changes)
    assert decide(client, case.id).status_code == 200
    body = {"summary": "Reckless overtaking.", "solution_details": "Suspend the driver for 3 days."}
    assert client.post(f"{L2}/{case.id}/solution-document", json=body).status_code == 201
    return case


def decide_at(client, base, case_id):
    body = {"action": "suspension", "outcome": "substantiated", "reasoning": "A safety risk to other road users."}
    return client.put(f"{base}/{case_id}/decision", json=body)


def sign_in_as(client, login):
    client.post("/api/auth/logout")
    assert sign_in(client, login, PASSWORD).status_code == 200


@pytest.fixture
def staff(db, area):
    area.staff = make_user(db, "ground@sprpta.test", UserRole.IMPLEMENTING_STAFF, full_name="Sunil Fernando")
    area.other_staff = make_user(db, "ground2@sprpta.test", UserRole.IMPLEMENTING_STAFF, full_name="Kasun Perera")
    return area


def search(client, text):
    return client.get(f"{IS}/search", params={"q": text})


# ---------------------------------------------------------------- finding a case


def test_a_case_is_found_by_its_number_in_any_of_the_usual_forms(client, db, staff):
    case = to_implementation(client, db, staff)
    sign_in_as(client, "ground@sprpta.test")
    number = case.id
    for text in (str(number), f"{number:06d}", case.reference_number, case.reference_number.lower(), f"  {number} "):
        found = search(client, text)
        assert found.status_code == 200 and found.json()["id"] == number, text


def test_a_reference_with_the_wrong_year_or_number_is_not_a_match(client, db, staff):
    case = to_implementation(client, db, staff)
    sign_in_as(client, "ground@sprpta.test")
    wrong_year = case.reference_number.replace("2026", "2025")
    for text in (wrong_year, "999999", "abc", "SPRPTA-2026-", " "):
        assert search(client, text).status_code in (404, 422), text


def test_a_case_still_being_decided_is_not_found(client, db, staff):
    case = forwarded(db, staff)  # forwarded, no decision and no solution document yet
    sign_in_as(client, "ground@sprpta.test")
    r = search(client, str(case.id))
    assert r.status_code == 404 and r.json()["detail"]["code"] == "not_found"


def test_the_case_shows_what_to_do_and_nothing_about_the_complainant(client, db, staff):
    case = to_implementation(client, db, staff)
    sign_in_as(client, "ground@sprpta.test")
    body = search(client, str(case.id)).json()
    assert body["status_label"] == "Awaiting implementation" and body["can_mark_done"] is True
    assert body["action"] == "Suspension" and body["instruction"] == "Suspend the driver for 3 days."
    assert body["vehicle"] == "SP NB-2345" and body["area"] == "Galle"
    text = str(body)
    for private in ("Kamala Fernando", "0771234567", "Overtook on a blind bend"):
        assert private not in text
    assert "description" not in body and "complainant" not in body


# ---------------------------------------------------------------- the deadline


def close_by_after(client, db, case, days_ago):
    """The deadline shown for a case registered this many days ago. The low severity of the tests has its own target."""
    case.registered_at = datetime.now(LOCAL) - timedelta(days=days_ago)
    db.commit()
    return client.get(f"{IS}/{case.id}").json()["close_by"]


def test_the_case_shows_the_same_deadline_the_officer_sees_until_it_is_done(client, db, staff):
    case = to_implementation(client, db, staff)
    officers = client.get(f"{L2}/{case.id}").json()
    sign_in_as(client, "ground@sprpta.test")
    shown = client.get(f"{IS}/{case.id}").json()["close_by"]
    assert datetime.fromisoformat(shown["at"]) == datetime.fromisoformat(officers["due_at"])
    assert client.post(f"{IS}/{case.id}/done", json={"note": "Done."}).json()["close_by"] is None


def test_the_deadline_says_how_long_is_left_and_when_it_has_passed(client, db, staff):
    case = to_implementation(client, db, staff)
    target = staff.low.close_days
    sign_in_as(client, "ground@sprpta.test")
    far = close_by_after(client, db, case, target - 10)
    assert far["days_left"] == 10 and not far["overdue"] and not far["due_soon"]
    near = close_by_after(client, db, case, target - 2)
    assert near["days_left"] == 2 and near["due_soon"] and not near["overdue"]
    late = close_by_after(client, db, case, target + 3)
    assert late["days_left"] == -3 and late["overdue"] and not late["due_soon"]
    case.paused_total = timedelta(days=5)  # time spent Incomplete does not count
    assert close_by_after(client, db, case, target + 3)["days_left"] == 2


def test_an_escalated_case_keeps_level_3s_deadline(client, db, staff):
    case = to_implementation(client, db, staff)
    case.escalated_at = datetime.now(LOCAL)
    db.commit()
    sign_in_as(client, "ground@sprpta.test")
    assert client.get(f"{IS}/{case.id}").json()["close_by"] is not None


# ---------------------------------------------------------------- marking it done


def test_mark_as_done_records_who_when_and_how_and_moves_the_case_on(client, db, staff):
    case = to_implementation(client, db, staff)
    sign_in_as(client, "ground@sprpta.test")
    r = client.post(f"{IS}/{case.id}/done", json={"note": "  Suspension served from Monday.  "})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "done_awaiting_approval" and body["can_mark_done"] is False
    assert body["done"]["done_by"] == "Sunil Fernando" and body["done"]["note"] == "Suspension served from Monday."
    assert body["can_add_proof"] is True

    db.expire_all()
    record = db.scalar(select(ImplementationRecord).where(ImplementationRecord.complaint_id == case.id))
    assert record.done_by_user_id == staff.staff.id and record.approved_at is None
    audit = db.scalar(select(AuditLog).where(AuditLog.action == "implementation.mark_done"))
    assert audit.complaint_id == case.id and audit.to_status == ComplaintStatus.DONE_AWAITING_APPROVAL


def test_a_note_is_required(client, db, staff):
    case = to_implementation(client, db, staff)
    sign_in_as(client, "ground@sprpta.test")
    for note in ("", "   "):
        assert client.post(f"{IS}/{case.id}/done", json={"note": note}).status_code == 422
    assert client.get(f"{IS}/{case.id}").json()["can_mark_done"] is True


def test_a_case_can_only_be_marked_done_once(client, db, staff):
    case = to_implementation(client, db, staff)
    sign_in_as(client, "ground@sprpta.test")
    assert client.post(f"{IS}/{case.id}/done", json={"note": "Done."}).status_code == 200
    again = client.post(f"{IS}/{case.id}/done", json={"note": "Done again."})
    assert again.status_code == 409 and again.json()["detail"]["code"] == "not_pending"


def test_only_a_case_waiting_for_implementation_can_be_marked_done(client, db, staff):
    case = forwarded(db, staff)
    sign_in_as(client, "ground@sprpta.test")
    assert client.post(f"{IS}/{case.id}/done", json={"note": "Done."}).status_code == 404


def test_the_day_it_was_carried_out_can_be_an_earlier_day_but_not_a_future_one(client, db, staff):
    case = to_implementation(client, db, staff)
    sign_in_as(client, "ground@sprpta.test")
    tomorrow = (datetime.now(LOCAL) + timedelta(days=1)).date().isoformat()
    assert client.post(f"{IS}/{case.id}/done", json={"note": "x", "carried_out_on": tomorrow}).status_code == 422
    long_ago = (datetime.now(LOCAL) - timedelta(days=30)).date().isoformat()
    r = client.post(f"{IS}/{case.id}/done", json={"note": "x", "carried_out_on": long_ago})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "before_decision"
    today = datetime.now(LOCAL).date().isoformat()
    assert client.post(f"{IS}/{case.id}/done", json={"note": "x", "carried_out_on": today}).status_code == 200


# ---------------------------------------------------------------- proof files


@pytest.fixture
def uploads(tmp_path, monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))


def test_the_person_who_marked_it_done_can_add_and_open_proof(client, db, staff, uploads):
    case = to_implementation(client, db, staff)
    sign_in_as(client, "ground@sprpta.test")
    assert client.post(f"{IS}/{case.id}/proof", files={"file": ("p.png", PNG, "image/png")}).status_code == 409  # not done yet
    client.post(f"{IS}/{case.id}/done", json={"note": "Done."})
    r = client.post(f"{IS}/{case.id}/proof", files={"file": ("receipt.png", PNG, "image/png")})
    assert r.status_code == 201 and r.json()["file_name"] == "receipt.png"
    shown = client.get(f"{IS}/{case.id}").json()["done"]["proof"]
    assert [p["file_name"] for p in shown] == ["receipt.png"]
    opened = client.get(f"{IS}/{case.id}/proof/{shown[0]['id']}")
    assert opened.status_code == 200 and opened.content == PNG
    assert opened.headers["x-content-type-options"] == "nosniff"


def test_someone_else_cannot_add_proof_and_a_bad_file_is_refused(client, db, staff, uploads):
    case = to_implementation(client, db, staff)
    sign_in_as(client, "ground@sprpta.test")
    client.post(f"{IS}/{case.id}/done", json={"note": "Done."})
    bad = client.post(f"{IS}/{case.id}/proof", files={"file": ("run.exe", b"MZ", "application/x-msdownload")})
    assert bad.status_code == 415
    sign_in_as(client, "ground2@sprpta.test")
    other = client.post(f"{IS}/{case.id}/proof", files={"file": ("p.png", PNG, "image/png")})
    assert other.status_code == 404  # a case someone else marked done is not theirs to see
    assert client.get(f"{IS}/{case.id}").status_code == 404


def test_the_complainants_own_files_are_never_shown_to_the_ground_staff(client, db, staff, uploads):
    case = to_implementation(client, db, staff)
    evidence = ComplaintAttachment(
        complaint_id=case.id, file_name="evidence.png", storage_path="x/evidence.png", mime_type="image/png",
        size_bytes=3, uploaded_by_user_id=staff.l1.id,
    )
    db.add(evidence)
    db.commit()
    sign_in_as(client, "ground@sprpta.test")
    assert client.get(f"{IS}/{case.id}/proof/{evidence.id}").status_code == 404
    assert "evidence.png" not in str(client.get(f"{IS}/{case.id}").json())


# ---------------------------------------------------------------- approval by the officer


def test_the_officer_sees_the_work_and_approving_closes_the_case(client, db, staff, uploads):
    case = to_implementation(client, db, staff)
    sign_in_as(client, "ground@sprpta.test")
    client.post(f"{IS}/{case.id}/done", json={"note": "Suspension served."})
    client.post(f"{IS}/{case.id}/proof", files={"file": ("receipt.png", PNG, "image/png")})
    sign_in_as(client, "gihan@sprpta.test")

    detail = client.get(f"{L2}/{case.id}").json()
    assert detail["implementation"]["done_by"] == "Sunil Fernando" and detail["implementation"]["approved_at"] is None
    assert "receipt.png" in str(detail["attachments"])  # the proof is among the case's files

    r = client.post(f"{L2}/{case.id}/approve")
    assert r.status_code == 200
    closed = r.json()
    assert closed["status"] == "closed" and closed["implementation"]["approved_by"] == "Gihan Samaraweera"

    db.expire_all()
    record = db.scalar(select(ImplementationRecord).where(ImplementationRecord.complaint_id == case.id))
    assert record.approved_by_user_id == staff.officer.id and record.approved_at is not None
    assert db.scalar(select(AuditLog.id).where(AuditLog.action == "implementation.approve")) is not None
    thanks = db.scalar(select(OutboundMessage).where(OutboundMessage.message_type == MessageType.CLOSED))
    assert thanks is not None and thanks.complaint_id == case.id  # MSG-3 went to the complainant


def test_a_case_cannot_be_approved_before_the_work_is_done_or_twice(client, db, staff):
    case = to_implementation(client, db, staff)
    early = client.post(f"{L2}/{case.id}/approve")
    assert early.status_code == 409 and early.json()["detail"]["code"] == "not_awaiting_approval"
    sign_in_as(client, "ground@sprpta.test")
    client.post(f"{IS}/{case.id}/done", json={"note": "Done."})
    sign_in_as(client, "gihan@sprpta.test")
    assert client.post(f"{L2}/{case.id}/approve").status_code == 200
    assert client.post(f"{L2}/{case.id}/approve").status_code == 409


def test_an_officer_of_another_area_cannot_approve(client, db, staff):
    case = to_implementation(client, db, staff)
    sign_in_as(client, "ground@sprpta.test")
    client.post(f"{IS}/{case.id}/done", json={"note": "Done."})
    make_user(db, "matara@sprpta.test", UserRole.L2, area_id=staff.matara.id, full_name="Matara Officer")
    sign_in_as(client, "matara@sprpta.test")
    assert client.post(f"{L2}/{case.id}/approve").status_code == 404


def test_the_ground_staff_then_see_it_as_closed_with_no_more_changes(client, db, staff, uploads):
    case = to_implementation(client, db, staff)
    sign_in_as(client, "ground@sprpta.test")
    client.post(f"{IS}/{case.id}/done", json={"note": "Done."})
    sign_in_as(client, "gihan@sprpta.test")
    client.post(f"{L2}/{case.id}/approve")
    sign_in_as(client, "ground@sprpta.test")
    body = search(client, str(case.id)).json()
    assert body["status_label"] == "Closed" and body["done"]["approved"] is True
    assert body["can_mark_done"] is False and body["can_add_proof"] is False
    assert client.post(f"{IS}/{case.id}/proof", files={"file": ("p.png", PNG, "image/png")}).status_code == 409


# ---------------------------------------------------------------- who may use it


def test_only_implementing_staff_may_use_the_portal_and_approve_is_for_officers(client, db, staff):
    case = to_implementation(client, db, staff)
    assert search(client, str(case.id)).status_code == 403  # the signed-in officer
    assert client.post(f"{IS}/{case.id}/done", json={"note": "x"}).status_code == 403
    client.post("/api/auth/logout")
    assert search(client, str(case.id)).status_code == 401
    sign_in_as(client, "ground@sprpta.test")
    assert client.post(f"{L2}/{case.id}/approve").status_code == 403


# ---------------------------------------------------------------- downloading the solution document


def document_of(client, case):
    return client.get(f"{IS}/{case.id}/solution-document")


def test_the_solution_document_can_be_downloaded_and_the_download_is_audited(client, db, staff):
    case = to_implementation(client, db, staff)
    officers_copy = client.get(f"{L2}/{case.id}/solution-document").content
    sign_in_as(client, "ground@sprpta.test")
    assert search(client, str(case.id)).json()["has_document"] is True
    r = document_of(client, case)
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf"
    assert r.content == officers_copy and r.content.startswith(b"%PDF")
    assert r.headers["content-disposition"].startswith("attachment") and case.reference_number in r.headers["content-disposition"]
    assert r.headers["cache-control"] == "no-store"
    seen = db.scalars(select(AuditLog).where(AuditLog.action == "solution_document.view", AuditLog.actor_user_id == staff.staff.id))
    assert [a.complaint_id for a in seen] == [case.id]
    assert client.get(f"{IS}/{case.id}").json()["can_mark_done"] is True  # downloading changes nothing about the case


def test_a_case_without_a_solution_document_has_nothing_to_download(client, db, staff):
    case = forwarded(db, staff)
    assert decide(client, case.id).status_code == 200  # decided, but the document is not made yet
    sign_in_as(client, "ground@sprpta.test")
    assert document_of(client, case).status_code == 404


def test_the_document_follows_who_may_see_the_case(client, db, staff):
    case = to_implementation(client, db, staff)
    sign_in_as(client, "ground2@sprpta.test")
    assert document_of(client, case).status_code == 200  # still waiting, so any ground staff member may carry it out
    sign_in_as(client, "ground@sprpta.test")
    client.post(f"{IS}/{case.id}/done", json={"note": "Done."})
    assert document_of(client, case).status_code == 200
    sign_in_as(client, "ground2@sprpta.test")
    assert document_of(client, case).status_code == 404
    sign_in_as(client, "gihan@sprpta.test")
    assert document_of(client, case).status_code == 403  # the officers have their own way to it
    client.post("/api/auth/logout")
    assert document_of(client, case).status_code == 401


def test_a_document_missing_from_the_server_is_reported_and_not_audited(client, db, staff):
    case = to_implementation(client, db, staff)
    stored = db.scalar(select(SolutionDocument).where(SolutionDocument.complaint_id == case.id))
    (staff.tmp / stored.pdf_path).unlink()
    sign_in_as(client, "ground@sprpta.test")
    r = document_of(client, case)
    assert r.status_code == 404 and r.json()["detail"]["code"] == "file_missing"
    assert db.scalar(select(AuditLog.id).where(AuditLog.action == "solution_document.view")) is None


def test_the_document_of_a_case_level_3_decided_can_be_downloaded_too(client, db, staff):
    make_user(db, "chair@sprpta.test", UserRole.L3, full_name="The Chairman")
    case = forwarded(db, staff)
    client.post(f"{L2}/{case.id}/escalate", json={"reason": "Needs the Chairman."})
    sign_in_as(client, "chair@sprpta.test")
    assert decide_at(client, "/api/l3/cases", case.id).status_code == 200
    body = {"summary": "Reckless overtaking.", "solution_details": "Suspend the driver for 3 days."}
    assert client.post(f"/api/l3/cases/{case.id}/solution-document", json=body).status_code == 201
    sign_in_as(client, "ground@sprpta.test")
    assert document_of(client, case).content.startswith(b"%PDF")


# ---------------------------------------------------------------- the QR code on the document


def test_the_solution_document_carries_a_qr_code_that_opens_the_case(client, db, staff, monkeypatch):
    import segno

    from app.core.config import settings
    from app.services import solution_pdf

    seen = {}
    real = segno.make

    def spy(text, **kwargs):
        seen["text"] = text
        return real(text, **kwargs)

    monkeypatch.setattr(settings, "web_url", "https://sprpta.example/")
    monkeypatch.setattr(solution_pdf.segno, "make", spy)
    case = to_implementation(client, db, staff)
    assert seen["text"] == f"https://sprpta.example/is/cases?id={case.reference_number}"
    pdf = client.get(f"{L2}/{case.id}/solution-document")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


# ---------------------------------------------------------------- not walking through other people's cases


def test_a_case_done_by_someone_else_or_closed_by_them_cannot_be_found(client, db, staff):
    case = to_implementation(client, db, staff)
    sign_in_as(client, "ground@sprpta.test")
    client.post(f"{IS}/{case.id}/done", json={"note": "Done."})
    assert search(client, str(case.id)).status_code == 200  # their own, still visible
    sign_in_as(client, "ground2@sprpta.test")
    assert search(client, str(case.id)).status_code == 404
    assert client.post(f"{IS}/{case.id}/done", json={"note": "x"}).status_code == 404
    sign_in_as(client, "gihan@sprpta.test")
    client.post(f"{L2}/{case.id}/approve")
    sign_in_as(client, "ground2@sprpta.test")
    assert search(client, str(case.id)).status_code == 404  # closed, and not theirs
    sign_in_as(client, "ground@sprpta.test")
    assert search(client, str(case.id)).status_code == 200


def test_a_case_still_waiting_can_be_found_by_any_ground_staff(client, db, staff):
    case = to_implementation(client, db, staff)
    sign_in_as(client, "ground2@sprpta.test")
    assert search(client, str(case.id)).status_code == 200


def test_searches_are_limited_per_staff_member(client, db, staff):
    case = to_implementation(client, db, staff)
    sign_in_as(client, "ground@sprpta.test")
    for _ in range(40):
        assert search(client, str(case.id + 999)).status_code == 404
    blocked = search(client, str(case.id))
    assert blocked.status_code == 429 and blocked.json()["detail"]["code"] == "too_many_searches"
    sign_in_as(client, "ground2@sprpta.test")  # another person is not affected
    assert search(client, str(case.id)).status_code == 200
    case_searches.reset()


def test_only_the_chairman_approves_an_escalated_case(client, db, staff, uploads):
    make_user(db, "chair@sprpta.test", UserRole.L3, full_name="The Chairman")
    case = forwarded(db, staff)
    assert client.post(f"{L2}/{case.id}/escalate", json={"reason": "Needs the Chairman."}).status_code == 200
    sign_in_as(client, "chair@sprpta.test")
    assert decide_at(client, "/api/l3/cases", case.id).status_code == 200
    body = {"summary": "Reckless overtaking.", "solution_details": "Suspend the driver for 3 days."}
    assert client.post(f"/api/l3/cases/{case.id}/solution-document", json=body).status_code == 201
    sign_in_as(client, "ground@sprpta.test")
    assert client.post(f"{IS}/{case.id}/done", json={"note": "Done."}).status_code == 200

    sign_in_as(client, "gihan@sprpta.test")
    refused = client.post(f"{L2}/{case.id}/approve")
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "escalated"
    assert client.get(f"{L2}/{case.id}").json()["status"] == "done_awaiting_approval"  # still visible, unchanged

    sign_in_as(client, "chair@sprpta.test")
    approved = client.post(f"/api/l3/cases/{case.id}/approve")
    assert approved.status_code == 200 and approved.json()["status"] == "closed"
