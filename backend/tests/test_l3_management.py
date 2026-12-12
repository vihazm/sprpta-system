"""The Level 3 chairman: recommendation management, reports and the audit trail (UC-L3-03 to UC-L3-05, UI-L3-05 to 08)."""

from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.core.enums import ComplaintStatus, PersonType, RecommendationType, RejectionType
from app.core.roles import UserRole
from app.models import AuditLog, Person, Recommendation
from tests.conftest import make_complainant, make_user
from tests.test_l2_cases import area, decide, forwarded  # noqa: F401  (area is a fixture)
from tests.test_l3_cases import as_chairman, escalate

RECOMMENDATIONS = "/api/l3/recommendations"
REPORTS = "/api/l3/reports"
AUDIT = "/api/l3/audit"


@pytest.fixture
def chair(db, area):
    area.chairman = make_user(db, "chairman@sprpta.test", UserRole.L3, full_name="Chairman Silva")
    return area


@pytest.fixture
def register(db, area):
    """An improvement suggestion and a commendation of a conductor, both New."""
    conductor = Person(full_name="Sunil Jayasena", person_type=PersonType.CONDUCTOR)
    db.add(conductor)
    db.flush()
    suggestion = Recommendation(
        recommendation_type=RecommendationType.IMPROVEMENT, title="Shaded benches", details="At the stand.",
        entered_by_user_id=area.l1.id,
    )
    commendation = Recommendation(
        recommendation_type=RecommendationType.COMMENDATION, title="Helpful conductor", details="Helped a rider.",
        entered_by_user_id=area.l1.id, subject_person_id=conductor.id,
    )
    db.add_all([suggestion, commendation])
    db.commit()
    return suggestion, commendation


def set_status(client, recommendation, status):
    return client.put(f"{RECOMMENDATIONS}/{recommendation.id}/status", json={"status": status})


# ---------------------------------------------------------------- access


def test_only_level_three_uses_these_screens(client, db, chair, register):
    suggestion, _ = register
    urls = [RECOMMENDATIONS, f"{RECOMMENDATIONS}/{suggestion.id}", REPORTS + "/cases", REPORTS + "/options", AUDIT]
    for url in urls:
        assert client.get(url).status_code == 403  # the signed-in area officer
    assert set_status(client, suggestion, "acknowledged").status_code == 403
    as_chairman(client)
    for url in urls:
        assert client.get(url).status_code == 200
    client.post("/api/auth/logout")
    assert client.get(AUDIT).status_code == 401


# ---------------------------------------------------------------- recommendations


def test_level_three_sees_every_recommendation_and_can_filter(client, db, chair, register):
    as_chairman(client)
    page = client.get(RECOMMENDATIONS).json()
    assert page["total"] == 2 and page["counts"]["new"] == 2
    only = client.get(RECOMMENDATIONS, params={"type": "commendation"}).json()
    assert [r["title"] for r in only["items"]] == ["Helpful conductor"]


def test_level_three_changes_the_status_and_the_history_shows_it(client, db, chair, register):
    suggestion, _ = register
    as_chairman(client)
    detail = set_status(client, suggestion, "under_consideration").json()
    assert detail["status"] == "under_consideration" and detail["status_changed_at"]
    detail = set_status(client, suggestion, "accepted_implemented").json()

    change = detail["history"][0]
    assert (change["action"], change["from_status"], change["to_status"]) == (
        "recommendation.status_change", "under_consideration", "accepted_implemented",
    )
    assert change["actor_name"] == "Chairman Silva"
    assert len(detail["history"]) == 2
    db.refresh(suggestion)
    assert suggestion.status_changed_by_user_id is not None and suggestion.verified_at is None


def test_saving_the_same_status_changes_nothing(client, db, chair, register):
    suggestion, _ = register
    as_chairman(client)
    set_status(client, suggestion, "acknowledged")
    again = set_status(client, suggestion, "acknowledged")
    assert again.status_code == 200 and len(again.json()["history"]) == 1


def test_only_a_commendation_can_be_verified(client, db, chair, register):
    suggestion, commendation = register
    as_chairman(client)
    refused = set_status(client, suggestion, "commendation_verified")
    assert refused.status_code == 422 and refused.json()["detail"]["code"] == "not_a_commendation"
    db.refresh(suggestion)
    assert suggestion.status.value == "new"

    assert set_status(client, commendation, "commendation_verified").status_code == 200
    db.refresh(commendation)
    assert commendation.verified_at is not None  # the rating counts it from this date

    set_status(client, commendation, "acknowledged")  # taking it back removes the date again
    db.refresh(commendation)
    assert commendation.verified_at is None


def test_a_portal_suggestion_waiting_for_level_one_is_not_in_the_register(client, db, chair):
    account = make_complainant(db, "rider@example.com")
    waiting = Recommendation(
        recommendation_type=RecommendationType.IMPROVEMENT, title="Waiting", details="Not checked yet.",
        complainant_account_id=account.id,
    )
    db.add(waiting)
    db.commit()
    as_chairman(client)
    assert client.get(RECOMMENDATIONS).json()["total"] == 0
    assert set_status(client, waiting, "acknowledged").status_code == 404
    assert client.put(f"{RECOMMENDATIONS}/999999/status", json={"status": "declined"}).status_code == 404


def test_an_unknown_status_is_refused(client, db, chair, register):
    suggestion, _ = register
    as_chairman(client)
    assert set_status(client, suggestion, "not_a_status").status_code == 422


# ---------------------------------------------------------------- the audit trail


def test_the_audit_trail_is_read_only(client, db, chair):
    as_chairman(client)
    for send in (client.post, client.put, client.patch, client.delete):
        assert send(AUDIT).status_code == 405


def test_the_audit_trail_filters_by_user_case_action_and_date(client, db, chair):
    case = escalate(client, forwarded(db, chair))
    other = forwarded(db, chair)
    assert decide(client, other.id).status_code == 200  # an entry by the same officer, on another case
    as_chairman(client)

    everything = client.get(AUDIT).json()
    assert everything["total"] == len(everything["items"]) >= 3
    assert everything["items"][0]["id"] > everything["items"][-1]["id"]  # newest first
    assert "complaint.escalate" in everything["actions"]
    officer = next(u for u in everything["users"] if u["name"] == "Gihan Samaraweera")

    by_case = client.get(AUDIT, params={"case": case.reference_number}).json()
    assert {e["reference_number"] for e in by_case["items"]} == {case.reference_number}
    assert all(e["openable"] for e in by_case["items"])  # the case was escalated to Level 3

    by_action = client.get(AUDIT, params={"action": "decision.create"}).json()
    assert [e["reference_number"] for e in by_action["items"]] == [other.reference_number]
    assert by_action["items"][0]["openable"] is False  # not escalated, so Level 3 cannot open it

    by_user = client.get(AUDIT, params={"user_id": officer["id"]}).json()
    assert by_user["total"] >= 2 and {e["actor_name"] for e in by_user["items"]} == {"Gihan Samaraweera"}

    today = date.today().isoformat()
    assert client.get(AUDIT, params={"date_from": today, "date_to": today}).json()["total"] == everything["total"]
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    assert client.get(AUDIT, params={"date_to": yesterday}).json()["total"] == 0


def test_the_audit_trail_shows_status_changes_and_reasons(client, db, chair):
    case = escalate(client, forwarded(db, chair), reason="Beyond my powers.")
    as_chairman(client)
    entry = client.get(AUDIT, params={"action": "complaint.escalate"}).json()["items"][0]
    assert entry["reason"] == "Beyond my powers." and entry["to_status"] == "escalated"
    assert entry["actor_role"] == "l2" and entry["complaint_id"] == case.id


def test_the_audit_trail_pages_and_rejects_a_backwards_period(client, db, chair):
    as_chairman(client)
    db.add_all(AuditLog(actor_role="system", action="test.entry", entity_type="test", entity_id=n) for n in range(30))
    db.commit()
    first = client.get(AUDIT, params={"action": "test.entry"}).json()
    assert first["total"] == 30 and len(first["items"]) == first["page_size"] == 25
    second = client.get(AUDIT, params={"action": "test.entry", "page": 2}).json()
    assert len(second["items"]) == 5
    assert client.get(AUDIT, params={"date_from": "2026-02-01", "date_to": "2026-01-01"}).status_code == 422


# ---------------------------------------------------------------- reports


def test_the_cases_report_lists_registered_cases_and_filters(client, db, chair):
    galle = forwarded(db, chair)
    matara = forwarded(db, chair, area=chair.matara, vehicle=chair.other_bus, severity=chair.critical, age=timedelta(days=3))
    as_chairman(client)

    report = client.get(f"{REPORTS}/cases").json()
    assert report["title"] == "Complaint register" and report["total"] == 2
    assert report["columns"][0] == "Reference" and "Overdue" in report["columns"]
    assert report["rows"][0][0] == galle.reference_number  # newest first
    late = {row[0]: row[-1] for row in report["rows"]}
    assert late[matara.reference_number] == "Yes" and late[galle.reference_number] == "No"

    in_matara = client.get(f"{REPORTS}/cases", params={"area_id": chair.matara.id}).json()
    assert [row[0] for row in in_matara["rows"]] == [matara.reference_number]
    assert client.get(f"{REPORTS}/cases", params={"severity_id": chair.low.id}).json()["total"] == 1
    assert client.get(f"{REPORTS}/cases", params={"status": "closed"}).json()["total"] == 0
    far_back = client.get(f"{REPORTS}/cases", params={"date_to": "2020-01-01"}).json()
    assert far_back["total"] == 0 and far_back["rows"] == []


def test_a_rejected_case_has_no_reference_number_and_shows_a_blank_cell(client, db, chair):
    forwarded(
        db, chair, reference_number=None, status=ComplaintStatus.REJECTED,
        rejection_type=RejectionType.SPAM, rejection_reason="Spam.",
    )
    as_chairman(client)
    report = client.get(f"{REPORTS}/cases")
    assert report.status_code == 200 and report.json()["rows"][0][0] == ""
    assert client.get(f"{REPORTS}/cases/export").status_code == 200


def test_the_reports_hold_no_complainant_details(client, db, chair):
    forwarded(db, chair)
    as_chairman(client)
    text = client.get(f"{REPORTS}/cases").text + client.get(f"{REPORTS}/cases/export").text
    assert "Kamala" not in text and "0771234567" not in text


def test_the_decisions_report_lists_decided_cases(client, db, chair):
    case = forwarded(db, chair)
    assert decide(client, case.id).status_code == 200
    forwarded(db, chair)  # not decided
    as_chairman(client)

    report = client.get(f"{REPORTS}/decisions").json()
    assert report["total"] == 1
    row = dict(zip(report["columns"], report["rows"][0], strict=True))
    assert row["Reference"] == case.reference_number and row["Action"] == "Suspension"
    assert row["Outcome"] == "Substantiated" and row["Decided by"] == "Gihan Samaraweera"
    assert client.get(f"{REPORTS}/decisions", params={"area_id": chair.matara.id}).json()["total"] == 0


def test_the_recommendations_report_filters_by_type_and_status(client, db, chair, register):
    _, commendation = register
    as_chairman(client)
    set_status(client, commendation, "commendation_verified")

    report = client.get(f"{REPORTS}/recommendations").json()
    assert report["total"] == 2
    verified = client.get(f"{REPORTS}/recommendations", params={"recommendation_status": "commendation_verified"}).json()
    row = dict(zip(verified["columns"], verified["rows"][0], strict=True))
    assert row["Title"] == "Helpful conductor" and row["Person commended"] == "Sunil Jayasena"
    assert row["Status"] == "Commendation verified" and row["Type"] == "Commendation"
    improvements = client.get(f"{REPORTS}/recommendations", params={"recommendation_type": "improvement"}).json()
    assert [r[2] for r in improvements["rows"]] == ["Shaded benches"]


def test_the_preview_shows_the_first_rows_and_the_export_all_of_them(client, db, chair, monkeypatch):
    from app.services import l3_report_service

    monkeypatch.setattr(l3_report_service, "PREVIEW_ROWS", 2)
    for _ in range(3):
        forwarded(db, chair)
    as_chairman(client)
    assert len(client.get(f"{REPORTS}/cases").json()["rows"]) == 2
    assert client.get(f"{REPORTS}/cases").json()["total"] == 3
    lines = client.get(f"{REPORTS}/cases/export").text.strip().splitlines()
    assert len(lines) == 1 + 3  # the header and every case


def test_the_export_is_a_csv_file_and_is_audited(client, db, chair):
    forwarded(db, chair, subject="=HYPERLINK(\"http://example.com\")")
    as_chairman(client)
    response = client.get(f"{REPORTS}/cases/export", params={"area_id": chair.galle.id})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    assert response.text.startswith("﻿Reference,Registered")
    assert "'=HYPERLINK" in response.text  # shown as text, never run as a formula by a spreadsheet

    entry = db.scalars(select(AuditLog).where(AuditLog.action == "report.export")).one()
    assert entry.actor_role == "l3" and entry.details["report"] == "cases"
    assert entry.details["filters"] == {"area_id": chair.galle.id}


def test_reports_reject_a_bad_type_or_period(client, db, chair):
    as_chairman(client)
    assert client.get(f"{REPORTS}/ratings").status_code == 422
    assert client.get(f"{REPORTS}/cases", params={"date_from": "2026-02-01", "date_to": "2026-01-01"}).status_code == 422
    options = client.get(f"{REPORTS}/options").json()
    assert {o["name"] for o in options["areas"]} >= {"Galle", "Matara"}
    assert {"categories", "severities", "mediums"} <= options.keys()
