from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.core.config import settings
from app.core.enums import ComplaintStatus, PersonType, VehicleType
from app.core.roles import UserRole
from app.core.timezone import LOCAL
from app.models import (
    Area,
    AuditLog,
    Complaint,
    ComplaintAttachment,
    ComplaintCategory,
    ComplaintCategoryTarget,
    ComplaintDutySnapshot,
    ComplaintMedium,
    Permit,
    Person,
    RouteStand,
    Severity,
    Vehicle,
)
from app.core.enums import PlaceKind
from tests.conftest import make_user, sign_in, target_id

URL = "/api/l1/complaints"
TODAY = datetime.now(LOCAL).date().isoformat()
YEAR = datetime.now(LOCAL).year


class Lists:
    """The master data the form depends on, and the signed-in L1 user."""


@pytest.fixture
def lists(db, client, galle, tmp_path, monkeypatch) -> Lists:
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path))
    data = Lists()
    data.area = galle
    data.officer = make_user(db, "ruwan@sprpta.test", UserRole.L2, area_id=galle.id, full_name="Ruwan Silva")
    data.l1 = make_user(db, "office@sprpta.test", UserRole.L1, full_name="Office Staff")
    data.medium = ComplaintMedium(name="WhatsApp")
    data.portal = ComplaintMedium(name="Portal", is_system=True)
    data.category = ComplaintCategory(name="Overcharging")
    data.severity = Severity(
        name="High", rank=2, forward_days=1, decide_days=3, close_days=7, rating_weight=4
    )
    owner = Person(full_name="Nimal Perera", person_type=PersonType.OWNER)
    data.route = RouteStand(kind=PlaceKind.ROUTE, name="Galle - Matara", area_id=galle.id)
    data.owner = owner
    data.driver_target = target_id(db, "driver")
    db.add_all([data.medium, data.portal, data.category, data.severity, data.route, owner])
    db.flush()
    data.vehicle = Vehicle(
        vehicle_number="SP NB-2345", vehicle_type=VehicleType.BUS, registered_area_id=galle.id, owner_person_id=owner.id
    )
    db.add(data.vehicle)
    db.flush()
    db.add(Permit(permit_number="GL-BP-0101", vehicle_id=data.vehicle.id, holder_person_id=owner.id))
    db.commit()
    sign_in(client, "office@sprpta.test")
    return data


def form(lists: Lists, **changes) -> dict:
    """A complete form, ready to forward."""
    body = {
        "medium_id": lists.medium.id,
        "is_anonymous": False,
        "complainant_name": "Kamala Fernando",
        "mobile": "0771234567",
        "email": "Kamala@Example.lk",
        "complaint_date": TODAY,
        "vehicle_number": "sp nb-2345",
        "route_stand_id": lists.route.id,
        "target_type_id": lists.driver_target,
        "category_id": lists.category.id,
        "severity_id": lists.severity.id,
        "subject": "Charged more than the fare",
        "description": "The conductor asked for double the fare.",
    }
    return {**body, **changes}


def error_code(response) -> str:
    return response.json()["detail"]["code"]


def new_draft(client, lists, **changes) -> dict:
    response = client.post(URL, json=form(lists, **changes))
    assert response.status_code == 201, response.text
    return response.json()


# ---------------------------------------------------------------- access


def test_only_level_one_staff_may_use_the_complaint_api(client, db, lists):
    client.post("/api/auth/logout")
    assert client.get(f"{URL}/options").status_code == 401
    make_user(db, "admin@sprpta.test", UserRole.ADMIN)
    sign_in(client, "admin@sprpta.test")
    assert client.get(f"{URL}/options").status_code == 403
    assert client.post(URL, json={}).status_code == 403


# ---------------------------------------------------------------- lookups


def test_options_list_the_form_choices_without_the_portal_medium(client, lists):
    options = client.get(f"{URL}/options").json()
    assert [m["name"] for m in options["mediums"]] == ["WhatsApp"]
    assert options["categories"][0]["name"] == "Overcharging"
    assert options["severities"][0] == {"id": lists.severity.id, "name": "High", "forward_days": 1}


def test_vehicle_lookup_ignores_case_spaces_and_hyphens_and_fills_in_the_record(client, lists):
    for typed in ("spnb-2345", "SP NB 2345", "sp-nb-2345", "SPNB2345"):
        assert client.get(f"{URL}/lookup/vehicle", params={"number": typed}).status_code == 200, typed
    found = client.get(f"{URL}/lookup/vehicle", params={"number": "spnb-2345"})
    assert found.status_code == 200
    assert found.json() | {"id": 0} == {
        "id": 0,
        "vehicle_number": "SP NB-2345",
        "vehicle_type": "bus",
        "area_id": lists.area.id,
        "area_name": "Galle",
        "permit_number": "GL-BP-0101",
        "owner_name": "Nimal Perera",
        "owner_person_id": lists.owner.id,
        "past_complaints": 0,
    }
    missing = client.get(f"{URL}/lookup/vehicle", params={"number": "XX 0000"})
    assert missing.status_code == 404 and error_code(missing) == "vehicle_not_found"


def test_people_search_filters_by_name_and_type(client, db, lists):
    db.add(Person(full_name="Saman Kumara", person_type=PersonType.DRIVER))
    db.add(Person(full_name="Saman Perera", person_type=PersonType.CONDUCTOR))
    db.commit()
    found = client.get(f"{URL}/lookup/people", params={"search": "saman", "person_type": "driver"}).json()
    assert [p["full_name"] for p in found] == ["Saman Kumara"]
    assert client.get(f"{URL}/lookup/people").json() == []


# ---------------------------------------------------------------- saving the form


def test_a_draft_takes_its_permit_owner_and_area_from_the_vehicle(client, db, lists):
    draft = new_draft(client, lists)
    assert draft["status"] == "draft"
    assert draft["reference_number"] is None
    assert draft["mobile"] == "+94771234567" and draft["email"] == "kamala@example.lk"  # both normalised
    assert draft["vehicle"]["permit_number"] == "GL-BP-0101"
    assert draft["area_name"] == "Galle"
    row = db.get(Complaint, draft["id"])
    assert row.vehicle_id == lists.vehicle.id and row.owner_person_id is not None and row.permit_id is not None
    assert row.entered_by_user_id == lists.l1.id
    audit = db.scalars(select(AuditLog).where(AuditLog.complaint_id == row.id)).one()
    assert (audit.action, audit.to_status, audit.actor_role) == ("complaint.create", ComplaintStatus.DRAFT, "l1")


def test_the_person_the_complaint_is_about_is_returned_by_name(client, db, lists):
    driver = Person(full_name="Saman Kumara", person_type=PersonType.DRIVER)
    db.add(driver)
    db.commit()
    linked = new_draft(client, lists, subject_person_id=driver.id, subject_person_text="ignored")
    assert linked["subject_person_name"] == "Saman Kumara"
    typed = new_draft(client, lists, subject_person_text="  Unknown conductor ")
    assert typed["subject_person_name"] == "Unknown conductor"


def test_a_draft_can_be_saved_half_empty_and_an_unknown_vehicle_is_kept_as_typed(client, lists):
    empty = client.post(URL, json={})
    assert empty.status_code == 201
    typed = new_draft(client, lists, vehicle_number="XX 0000")
    assert typed["vehicle_number"] == "XX 0000" and typed["vehicle"] is None and typed["area_id"] is None


def test_an_anonymous_complaint_keeps_no_name_and_no_contact(client, lists):
    draft = new_draft(client, lists, is_anonymous=True)
    assert draft["complainant_name"] is None and draft["mobile"] is None and draft["email"] is None


def test_the_form_is_checked(client, lists):
    cases = {
        "invalid_mobile": {"mobile": "not a number"},
        "invalid_email": {"email": "not an email"},
        "future_date": {"complaint_date": (date.today() + timedelta(days=2)).isoformat()},
        "unknown_medium": {"medium_id": 9999},
        "unknown_category": {"category_id": 9999},
        "unknown_severity": {"severity_id": 9999},
        "unknown_person": {"subject_person_id": 9999},
        "unknown_route_stand": {"route_stand_id": 9999},
    }
    for code, change in cases.items():
        response = client.post(URL, json=form(lists, **change))
        assert response.status_code == 422 and error_code(response) == code, code
    # Portal is the portal's own medium, not one L1 can choose.
    assert error_code(client.post(URL, json=form(lists, medium_id=lists.portal.id))) == "unknown_medium"
    assert client.post(URL, json={"subject": "x" * 201}).status_code == 422


def test_a_saved_form_can_be_changed_and_read_back(client, lists):
    draft = new_draft(client, lists)
    changed = client.put(f"{URL}/{draft['id']}", json=form(lists, subject="Rude conductor"))
    assert changed.status_code == 200 and changed.json()["subject"] == "Rude conductor"
    assert client.get(f"{URL}/{draft['id']}").json()["subject"] == "Rude conductor"
    assert client.get(f"{URL}/999999").status_code == 404
    assert client.put(f"{URL}/999999", json={}).status_code == 404


def test_open_complaints_are_listed_to_finish_later(client, lists):
    draft = new_draft(client, lists)
    incomplete = new_draft(client, lists, subject="Second")
    client.post(f"{URL}/{incomplete['id']}/incomplete")
    forwarded = new_draft(client, lists, subject="Third")
    client.put(f"{URL}/{forwarded['id']}/duplicates/{incomplete['id']}", json={"link_type": "not_duplicate"})
    assert client.post(f"{URL}/{forwarded['id']}/forward").status_code == 200

    everything = client.get(URL).json()["items"]
    assert {c["id"] for c in everything} == {draft["id"], incomplete["id"], forwarded["id"]}  # the list shows every case
    only_incomplete = client.get(URL, params={"status": "incomplete"}).json()["items"]
    assert [c["id"] for c in only_incomplete] == [incomplete["id"]]


# ---------------------------------------------------------------- incomplete and forward


def test_saving_as_incomplete_issues_the_reference_number_and_pauses_the_clock(client, db, lists):
    draft = new_draft(client, lists)
    saved = client.post(f"{URL}/{draft['id']}/incomplete").json()
    assert saved["status"] == "incomplete"
    assert saved["reference_number"] == f"SPRPTA-{YEAR}-{draft['id']:06d}"
    row = db.get(Complaint, draft["id"])
    assert row.registered_at is not None and row.paused_since is not None
    assert error_code(client.post(f"{URL}/{draft['id']}/incomplete")) == "already_incomplete"


def test_forwarding_goes_to_the_area_officer_and_issues_the_reference_number(client, db, lists):
    draft = new_draft(client, lists)
    sent = client.post(f"{URL}/{draft['id']}/forward")
    assert sent.status_code == 200
    body = sent.json()
    assert body["status"] == "forwarded"
    assert body["reference_number"].startswith(f"SPRPTA-{YEAR}-")
    assert body["assigned_l2_name"] == "Ruwan Silva" and body["forwarded_at"] is not None

    row = db.get(Complaint, draft["id"])
    assert row.assigned_l2_user_id == lists.officer.id and row.registered_at is not None
    audit = db.scalars(select(AuditLog).where(AuditLog.action == "complaint.forward")).one()
    assert (audit.from_status, audit.to_status) == (ComplaintStatus.DRAFT, ComplaintStatus.FORWARDED)
    assert audit.details == {"assigned_l2_user_id": lists.officer.id, "area_id": lists.area.id, "route_stand_id": None}


def test_finishing_an_incomplete_complaint_resumes_the_clock_and_keeps_its_number(client, db, lists):
    draft = new_draft(client, lists, subject=None)
    incomplete = client.post(f"{URL}/{draft['id']}/incomplete").json()
    assert error_code(client.post(f"{URL}/{draft['id']}/forward")) == "missing_details"

    client.put(f"{URL}/{draft['id']}", json=form(lists))
    sent = client.post(f"{URL}/{draft['id']}/forward").json()
    assert sent["status"] == "forwarded" and sent["reference_number"] == incomplete["reference_number"]
    assert sent["registered_at"] == incomplete["registered_at"]  # the clock started at the first registration
    row = db.get(Complaint, draft["id"])
    assert row.paused_since is None and row.paused_total > timedelta(0)


def test_forwarding_names_everything_that_is_missing(client, lists):
    draft = new_draft(
        client, lists, subject=None, description=" ", vehicle_number="XX 0000", complainant_name=None, route_stand_id=None
    )
    response = client.post(f"{URL}/{draft['id']}/forward")
    assert response.status_code == 422 and error_code(response) == "missing_details"
    message = response.json()["detail"]["message"]
    # A bus that is not on record no longer blocks forwarding by itself; it needs the officer to choose the area.
    # A route is optional now, and nothing about a daily trip is ever asked for.
    for needed in ("responsible area", "subject", "description", "complainant name"):
        assert needed in message
    for not_needed in ("medium", "route", "trip", "duty", "vehicle that is on record"):
        assert not_needed not in message


def test_an_anonymous_complaint_does_not_need_a_name_to_be_forwarded(client, lists):
    draft = new_draft(client, lists, is_anonymous=True)
    assert client.post(f"{URL}/{draft['id']}/forward").status_code == 200


def test_forwarding_needs_an_active_officer_for_the_area(client, db, lists):
    lists.officer.is_active = False
    db.commit()
    draft = new_draft(client, lists)
    response = client.post(f"{URL}/{draft['id']}/forward")
    assert response.status_code == 409 and error_code(response) == "no_officer"
    assert db.get(Complaint, draft["id"]).status == ComplaintStatus.DRAFT


def test_a_forwarded_complaint_can_no_longer_be_changed(client, lists):
    draft = new_draft(client, lists)
    client.post(f"{URL}/{draft['id']}/forward")
    uri = f"{URL}/{draft['id']}"
    attempts = [
        client.put(uri, json=form(lists)),
        client.post(f"{uri}/forward"),
        client.post(f"{uri}/incomplete"),
        client.post(f"{uri}/reject", json={"rejection_type": "spam", "reason": "Spam"}),
        client.post(f"{uri}/attachments", files={"file": ("a.pdf", b"x", "application/pdf")}),
    ]
    for response in attempts:
        assert response.status_code == 409 and error_code(response) == "not_editable"


# ---------------------------------------------------------------- reject


def test_rejecting_needs_a_reason_and_is_final(client, db, lists):
    draft = new_draft(client, lists)
    uri = f"{URL}/{draft['id']}/reject"
    assert client.post(uri, json={"rejection_type": "spam", "reason": "   "}).status_code == 422
    assert client.post(uri, json={"rejection_type": "spam"}).status_code == 422

    rejected = client.post(uri, json={"rejection_type": "out_of_jurisdiction", "reason": "A train, not covered"})
    assert rejected.status_code == 200
    body = rejected.json()
    assert (body["status"], body["rejection_type"]) == ("rejected", "out_of_jurisdiction")
    assert body["rejection_reason"] == "A train, not covered" and body["rejected_at"] is not None
    assert body["reference_number"] is None  # a draft that was never registered stays without one

    audit = db.scalars(select(AuditLog).where(AuditLog.action == "complaint.reject")).one()
    assert audit.reason == "A train, not covered"
    assert client.post(f"{URL}/{draft['id']}/forward").status_code == 409


def test_a_duplicate_is_rejected_with_the_earlier_case(client, db, lists):
    earlier = new_draft(client, lists)
    earlier_ref = client.post(f"{URL}/{earlier['id']}/forward").json()["reference_number"]
    draft = new_draft(client, lists)
    uri = f"{URL}/{draft['id']}/reject"

    no_case = client.post(uri, json={"rejection_type": "duplicate", "reason": "Same incident"})
    assert no_case.status_code == 422 and error_code(no_case) == "unknown_duplicate"
    unknown = client.post(uri, json={"rejection_type": "duplicate", "reason": "Same", "duplicate_of_reference": "NOPE"})
    assert error_code(unknown) == "unknown_duplicate"

    rejected = client.post(
        uri, json={"rejection_type": "duplicate", "reason": "Same incident", "duplicate_of_reference": earlier_ref}
    ).json()
    assert rejected["status"] == "rejected" and rejected["duplicate_of_reference"] == earlier_ref
    row = db.get(Complaint, draft["id"])
    assert row.duplicate_of_complaint_id == earlier["id"]


def test_rejecting_a_marked_duplicate_does_not_log_the_same_choice_twice(client, db, lists):
    earlier = new_draft(client, lists)
    earlier = client.post(f"{URL}/{earlier['id']}/forward").json()
    draft = new_draft(client, lists)
    client.put(f"{URL}/{draft['id']}/duplicates/{earlier['id']}", json={"link_type": "duplicate_of"})
    rejected = client.post(
        f"{URL}/{draft['id']}/reject",
        json={"rejection_type": "duplicate", "reason": "Same", "duplicate_of_reference": earlier["reference_number"]},
    )
    assert rejected.status_code == 200
    choices = db.scalars(select(AuditLog).where(AuditLog.action == "duplicate.decide")).all()
    assert len(choices) == 1


# ---------------------------------------------------------------- duplicate check


def test_possible_duplicates_are_the_earlier_cases_on_the_same_vehicle(client, db, lists):
    earlier = new_draft(client, lists, subject="Charged more than the fare")
    earlier = client.post(f"{URL}/{earlier['id']}/forward").json()
    other_vehicle = Vehicle(
        vehicle_number="SP NB-9999", vehicle_type=VehicleType.BUS, registered_area_id=lists.area.id
    )
    db.add(other_vehicle)
    db.commit()
    elsewhere = new_draft(client, lists, vehicle_number="SP NB-9999")
    client.post(f"{URL}/{elsewhere['id']}/incomplete")
    draft = new_draft(client, lists, subject="Charged more than the fare")

    found = client.get(f"{URL}/{draft['id']}/duplicates").json()
    assert [c["reference_number"] for c in found] == [earlier["reference_number"]]
    assert found[0]["match"] == 100 and found[0]["link_type"] is None
    assert client.get(f"{URL}/999999/duplicates").status_code == 404


def test_a_draft_without_a_vehicle_has_no_possible_duplicates(client, lists):
    draft = new_draft(client, lists, vehicle_number=None)
    assert client.get(f"{URL}/{draft['id']}/duplicates").json() == []


def test_the_duplicate_choice_is_stored_and_can_be_changed(client, db, lists):
    earlier = new_draft(client, lists)
    earlier = client.post(f"{URL}/{earlier['id']}/forward").json()
    draft = new_draft(client, lists)
    uri = f"{URL}/{draft['id']}/duplicates/{earlier['id']}"

    related = client.put(uri, json={"link_type": "related"})
    assert related.status_code == 200 and related.json()[0]["link_type"] == "related"
    changed = client.put(uri, json={"link_type": "not_duplicate"}).json()
    assert changed[0]["link_type"] == "not_duplicate"
    assert db.scalar(select(AuditLog.id).where(AuditLog.action == "duplicate.decide").limit(1)) is not None

    assert client.put(f"{URL}/{draft['id']}/duplicates/{draft['id']}", json={"link_type": "related"}).status_code == 404
    assert client.put(f"{URL}/{draft['id']}/duplicates/999999", json={"link_type": "related"}).status_code == 404
    assert client.put(uri, json={"link_type": "merged"}).status_code == 422


def test_every_possible_duplicate_needs_a_choice_before_forwarding(client, lists):
    earlier = new_draft(client, lists)
    earlier = client.post(f"{URL}/{earlier['id']}/forward").json()
    draft = new_draft(client, lists)

    blocked = client.post(f"{URL}/{draft['id']}/forward")
    assert blocked.status_code == 409 and error_code(blocked) == "duplicate_undecided"

    client.put(f"{URL}/{draft['id']}/duplicates/{earlier['id']}", json={"link_type": "not_duplicate"})
    assert client.post(f"{URL}/{draft['id']}/forward").status_code == 200


def test_a_complaint_marked_as_a_duplicate_cannot_be_forwarded(client, lists):
    earlier = new_draft(client, lists)
    earlier = client.post(f"{URL}/{earlier['id']}/forward").json()
    draft = new_draft(client, lists)
    client.put(f"{URL}/{draft['id']}/duplicates/{earlier['id']}", json={"link_type": "duplicate_of"})

    blocked = client.post(f"{URL}/{draft['id']}/forward")
    assert blocked.status_code == 409 and error_code(blocked) == "marked_duplicate"

    client.put(f"{URL}/{draft['id']}/duplicates/{earlier['id']}", json={"link_type": "related"})
    assert client.post(f"{URL}/{draft['id']}/forward").status_code == 200


# ---------------------------------------------------------------- evidence


def test_evidence_can_be_attached_and_removed_while_the_complaint_is_open(client, db, lists, tmp_path):
    draft = new_draft(client, lists)
    uri = f"{URL}/{draft['id']}/attachments"
    added = client.post(
        uri, files={"file": ("../../original message.pdf", b"%PDF-1.4 test", "application/pdf")},
        data={"description": "original message"},
    )
    assert added.status_code == 201
    file = added.json()
    assert file["file_name"] == "original message.pdf" and file["size_bytes"] == 13
    assert file["description"] == "original message"

    stored = db.get(ComplaintAttachment, file["id"])
    assert (tmp_path / stored.storage_path).read_bytes() == b"%PDF-1.4 test"
    assert stored.uploaded_by_user_id == lists.l1.id and stored.storage_path.startswith(f"complaints/{draft['id']}/")
    assert [a["id"] for a in client.get(f"{URL}/{draft['id']}").json()["attachments"]] == [file["id"]]

    assert client.delete(f"{uri}/{file['id']}").status_code == 204
    assert client.get(f"{URL}/{draft['id']}").json()["attachments"] == []
    db.refresh(stored)
    assert stored.removed_at is not None  # soft removal: the row stays
    assert client.delete(f"{uri}/{file['id']}").status_code == 404
    actions = db.scalars(select(AuditLog.action).where(AuditLog.action.like("attachment.%")).order_by(AuditLog.id)).all()
    assert actions == ["attachment.add", "attachment.remove"]


def test_evidence_files_are_checked(client, lists):
    uri = f"{URL}/{new_draft(client, lists)['id']}/attachments"
    wrong_type = client.post(uri, files={"file": ("run.exe", b"MZ", "application/x-msdownload")})
    assert wrong_type.status_code == 415 and error_code(wrong_type) == "file_type_not_allowed"
    empty = client.post(uri, files={"file": ("a.pdf", b"", "application/pdf")})
    assert empty.status_code == 422 and error_code(empty) == "empty_file"
    big = client.post(uri, files={"file": ("a.pdf", b"x" * (10 * 1024 * 1024 + 1), "application/pdf")})
    assert big.status_code == 413 and error_code(big) == "file_too_large"
    assert client.post(f"{URL}/999999/attachments", files={"file": ("a.pdf", b"x", "application/pdf")}).status_code == 404


PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 8


def test_evidence_contents_must_match_the_claimed_type(client, lists):
    uri = f"{URL}/{new_draft(client, lists)['id']}/attachments"
    for name, content, mime in [
        ("fake.png", b"this is not an image", "image/png"),
        ("fake.pdf", b"<html>not a pdf</html>", "application/pdf"),
        ("fake.jpg", PNG, "image/jpeg"),
        ("fake.webp", b"RIFF0000WAVE", "image/webp"),
        ("fake.txt", b"binary\x00data", "text/plain"),
    ]:
        response = client.post(uri, files={"file": (name, content, mime)})
        assert response.status_code == 415 and error_code(response) == "file_type_mismatch", name
    for name, content, mime in [
        ("ok.png", PNG, "image/png"),
        ("ok.jpg", b"\xff\xd8\xff\xe0data", "image/jpeg"),
        ("ok.webp", b"RIFF0000WEBPdata", "image/webp"),
        ("ok.pdf", b"%PDF-1.7 data", "application/pdf"),
        ("ok.txt", "plain text ස".encode(), "text/plain"),
        ("ok.eml", b"From: a@b.lk\r\nSubject: hi\r\n\r\nbody", "message/rfc822"),
    ]:
        assert client.post(uri, files={"file": (name, content, mime)}).status_code == 201, name


def test_a_complaint_holds_at_most_ten_files(client, lists):
    uri = f"{URL}/{new_draft(client, lists)['id']}/attachments"
    for _ in range(10):
        assert client.post(uri, files={"file": ("a.png", PNG, "image/png")}).status_code == 201
    eleventh = client.post(uri, files={"file": ("a.png", b"x", "image/png")})
    assert eleventh.status_code == 409 and error_code(eleventh) == "too_many_files"

def test_a_mobile_box_takes_only_a_mobile_and_an_email_box_only_an_email(client, lists):
    swapped = client.post(URL, json=form(lists, mobile="kamala@example.lk", email="0771234567"))
    assert swapped.status_code == 422 and error_code(swapped) == "invalid_mobile"
    only_email = new_draft(client, lists, mobile=None)
    assert only_email["mobile"] is None and only_email["email"] == "kamala@example.lk"


def test_the_incident_time_and_location_are_stored(client, db, lists):
    draft = new_draft(client, lists, incident_time="18:45", incident_location="  Galle bus stand ")
    assert draft["incident_time"] == "18:45:00" and draft["incident_location"] == "Galle bus stand"
    row = db.get(Complaint, draft["id"])
    assert (row.incident_time.isoformat(), row.incident_location) == ("18:45:00", "Galle bus stand")
    assert client.post(URL, json=form(lists, incident_time="25:99")).status_code == 422
    assert client.post(URL, json=form(lists, incident_location="x" * 201)).status_code == 422


@pytest.mark.parametrize(
    ("name", "content", "mime"),
    [
        ("voice.mp3", b"ID3\x04\x00\x00" + b"\x00" * 20, "audio/mpeg"),
        ("voice.mp3", b"\xff\xfb\x90\x00" + b"\x00" * 20, "audio/mpeg"),
        ("note.m4a", b"\x00\x00\x00\x18ftypM4A " + b"\x00" * 20, "audio/x-m4a"),
        ("note.wav", b"RIFF\x24\x00\x00\x00WAVEfmt " + b"\x00" * 20, "audio/wav"),
        ("note.ogg", b"OggS\x00\x02" + b"\x00" * 20, "audio/ogg"),
        ("clip.mp4", b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 20, "video/mp4"),
        ("clip.mov", b"\x00\x00\x00\x14ftypqt  " + b"\x00" * 20, "video/quicktime"),
        ("clip.webm", b"\x1a\x45\xdf\xa3" + b"\x00" * 20, "video/webm"),
    ],
)
def test_audio_and_video_evidence_is_accepted_when_the_contents_fit(client, lists, name, content, mime):
    uri = f"{URL}/{new_draft(client, lists)['id']}/attachments"
    added = client.post(uri, files={"file": (name, content, mime)})
    assert added.status_code == 201, added.text
    assert added.json()["mime_type"] == mime


def test_audio_and_video_are_checked_by_their_contents_and_their_own_size_limit(client, lists):
    uri = f"{URL}/{new_draft(client, lists)['id']}/attachments"
    fake = client.post(uri, files={"file": ("clip.mp4", b"not a video at all", "video/mp4")})
    assert fake.status_code == 415 and error_code(fake) == "file_type_mismatch"
    one_byte = client.post(uri, files={"file": ("a.mp3", b"\xff", "audio/mpeg")})
    assert one_byte.status_code == 415  # too short to be audio, and no crash

    big_audio = client.post(uri, files={"file": ("a.mp3", b"ID3" + b"x" * (25 * 1024 * 1024), "audio/mpeg")})
    assert big_audio.status_code == 413 and error_code(big_audio) == "file_too_large"
    ok_audio = client.post(uri, files={"file": ("b.mp3", b"ID3" + b"x" * (12 * 1024 * 1024), "audio/mpeg")})
    assert ok_audio.status_code == 201  # over the 10 MB of a document, within the audio limit
    big_doc = client.post(uri, files={"file": ("a.pdf", b"%PDF-" + b"x" * (10 * 1024 * 1024), "application/pdf")})
    assert big_doc.status_code == 413


# ---------------------------------------------------------------- possible duplicates: only close, recent ones block


def _register(client, lists, subject, description=None):
    earlier = new_draft(client, lists, subject=subject, **({"description": description} if description else {}))
    assert client.post(f"{URL}/{earlier['id']}/incomplete").status_code == 200  # issues its reference number
    return earlier


def test_only_a_close_match_has_to_be_decided_before_forwarding(client, db, lists):
    close = _register(client, lists, "Rude driver at the stand", "The driver was rude to passengers at the stand.")
    weak = _register(client, lists, "Zebra quantum", "Unrelated words about something else entirely.")
    draft = new_draft(client, lists, subject="Rude driver at the stand today", description="The driver was rude to passengers at the stand.")
    found = {c["id"]: c for c in client.get(f"{URL}/{draft['id']}/duplicates").json()}
    assert found[close["id"]]["must_decide"] is True and found[close["id"]]["match"] >= 60
    assert found[weak["id"]]["must_decide"] is False and found[weak["id"]]["match"] < 60  # same day and category, other words: shown, optional

    blocked = client.post(f"{URL}/{draft['id']}/forward")
    assert blocked.status_code == 409 and error_code(blocked) == "duplicate_undecided"
    client.put(f"{URL}/{draft['id']}/duplicates/{close['id']}", json={"link_type": "not_duplicate"})
    assert client.post(f"{URL}/{draft['id']}/forward").status_code == 200  # the weak one was never decided


def test_a_case_registered_long_ago_is_not_a_possible_duplicate(client, db, lists):
    old = _register(client, lists, "Rude driver at the stand")
    row = db.get(Complaint, old["id"])
    row.registered_at = datetime.now(LOCAL) - timedelta(days=40)
    db.commit()
    draft = new_draft(client, lists, subject="Rude driver at the stand")
    assert client.get(f"{URL}/{draft['id']}/duplicates").json() == []
    assert client.post(f"{URL}/{draft['id']}/forward").status_code == 200

    recent = _register(client, lists, "Rude driver at the stand")
    again = new_draft(client, lists, subject="Rude driver at the stand")
    ids = [c["id"] for c in client.get(f"{URL}/{again['id']}/duplicates").json()]
    assert recent["id"] in ids and old["id"] not in ids  # the recent one counts, the 40-day-old one still does not


# ---------------------------------------------------------------- the permit lookup


def test_a_permit_number_finds_its_vehicle(client, db, lists):
    for typed in ("GL-BP-0101", "gl-bp-0101", " GL-BP-0101 ", "GL-BP- 0101"):
        found = client.get(f"{URL}/lookup/permit", params={"number": typed})
        assert found.status_code == 200, typed
        assert found.json()["vehicle_number"] == "SP NB-2345" and found.json()["permit_number"] == "GL-BP-0101"
    missing = client.get(f"{URL}/lookup/permit", params={"number": "NOPE-1"})
    assert missing.status_code == 404 and error_code(missing) == "permit_not_found"
    assert client.get(f"{URL}/lookup/permit", params={"number": ""}).status_code == 422
    assert client.get(f"{URL}/lookup/permit", params={"number": "A" * 41}).status_code == 422
    assert client.get(f"{URL}/lookup/permit", params={"number": "%"}).status_code == 404  # not a wildcard
    client.post("/api/auth/logout")
    assert client.get(f"{URL}/lookup/permit", params={"number": "GL-BP-0101"}).status_code == 401


# ---------------------------------------------------------------- forward check, history, intake link


def test_forward_check_previews_without_changing_anything(client, db, lists):
    incomplete = new_draft(client, lists, subject=None)
    check = client.get(f"{URL}/{incomplete['id']}/forward-check").json()
    assert check["ready"] is False and "subject" in check["missing"] and check["blockers"]
    complete = new_draft(client, lists)
    check = client.get(f"{URL}/{complete['id']}/forward-check").json()
    assert check["ready"] is True and check["level2_officer"] == "Ruwan Silva" and check["blockers"] == []
    assert db.get(Complaint, complete["id"]).status == ComplaintStatus.DRAFT  # nothing moved
    assert client.post(f"{URL}/{complete['id']}/forward").status_code == 200
    after = client.get(f"{URL}/{complete['id']}/forward-check").json()
    assert after["ready"] is False and after["editable"] is False
    assert client.get(f"{URL}/999999/forward-check").status_code == 404


def test_forward_check_needs_a_level_one_officer(client, db, lists):
    draft = new_draft(client, lists)
    client.post("/api/auth/logout")
    assert client.get(f"{URL}/{draft['id']}/forward-check").status_code == 401
    make_user(db, "admin@sprpta.test", UserRole.ADMIN)
    sign_in(client, "admin@sprpta.test")
    assert client.get(f"{URL}/{draft['id']}/forward-check").status_code == 403
    assert client.get(f"{URL}/{draft['id']}/history").status_code == 403


def test_history_lists_the_complaint_events_only(client, db, lists):
    draft = new_draft(client, lists)
    other = new_draft(client, lists, subject="Another")
    client.post(f"{URL}/{draft['id']}/forward")
    page = client.get(f"{URL}/{draft['id']}/history").json()
    actions = [e["action"] for e in page["items"]]
    assert "complaint.forward" in actions and page["total"] == len(actions)
    assert all(e["actor"] for e in page["items"])
    forward = next(e for e in page["items"] if e["action"] == "complaint.forward")
    assert (forward["from_status"], forward["to_status"]) == ("draft", "forwarded")
    other_page = client.get(f"{URL}/{other['id']}/history").json()
    assert "complaint.forward" not in [e["action"] for e in other_page["items"]]
    assert client.get(f"{URL}/999999/history").status_code == 404


def test_an_intake_can_be_linked_once_and_found_again(client, db, lists):
    draft = new_draft(client, lists)
    intake = client.post("/api/l1/intake/text", json={"text": "Bus ND-7782 conductor was rude on 2026-12-10."}).json()
    link = client.post(f"/api/l1/intake/{intake['intake_id']}/link", json={"complaint_id": draft["id"]})
    assert link.status_code == 200 and link.json()["complaint_id"] == draft["id"]
    assert client.post(f"/api/l1/intake/{intake['intake_id']}/link", json={"complaint_id": draft["id"]}).status_code == 200
    found = client.get("/api/l1/intake", params={"complaint_id": draft["id"]}).json()
    assert [i["intake_id"] for i in found] == [intake["intake_id"]]
    other = new_draft(client, lists, subject="Other")
    refused = client.post(f"/api/l1/intake/{intake['intake_id']}/link", json={"complaint_id": other["id"]})
    assert refused.status_code == 409
    assert client.post("/api/l1/intake/999999/link", json={"complaint_id": draft["id"]}).status_code == 404
    client.post(f"{URL}/{draft['id']}/forward")
    fresh = client.post("/api/l1/intake/text", json={"text": "Bus ND-7782 overcharged."}).json()
    assert client.post(f"/api/l1/intake/{fresh['intake_id']}/link", json={"complaint_id": draft["id"]}).status_code == 409


def test_status_reports_each_capability_honestly(client, db, lists, monkeypatch):
    body = client.get("/api/l1/analysis/status").json()
    caps = body["capabilities"]
    assert caps["text"] == "available" and caps["email"] == "available"
    assert caps["llm_extraction"] == "disabled"  # off by default
    assert caps["semantic_duplicates"] == "not_configured"
    assert set(caps["image_ocr"].split()) <= {"available", "not_configured"}
    assert "http" not in str(body)  # no service address is ever returned
    monkeypatch.setattr("app.services.llm_extractor.settings.ai_extraction_enabled", True)
    monkeypatch.setattr("app.services.llm_extractor._probe", None)
    monkeypatch.setattr("app.services.llm_extractor.settings.ai_base_url", "http://127.0.0.1:9")
    assert client.get("/api/l1/analysis/status").json()["capabilities"]["llm_extraction"] == "unavailable"


# ---------------------------------------------------------------- simplified registration: bus number and date only


def test_a_complaint_is_forwarded_with_no_daily_trip_and_no_route(client, db, lists):
    draft = new_draft(client, lists, route_stand_id=None)
    assert draft["trip_id"] is None and draft["duty"] is None and draft["route_stand_id"] is None
    sent = client.post(f"{URL}/{draft['id']}/forward")
    assert sent.status_code == 200 and sent.json()["status"] == "forwarded"
    assert db.scalar(select(func.count()).select_from(ComplaintDutySnapshot)) == 0  # nothing about a trip was needed


def test_reported_details_and_special_notes_are_kept_and_create_no_person(client, db, lists):
    people_before = db.scalar(select(func.count()).select_from(Person))
    extra = {
        "reported_driver_name": "Sunil", "reported_conductor_name": "Nimal", "reported_owner_name": "Perera",
        "reported_route_number": "375/2", "reported_route_name": "Akuressa - Galle", "reported_origin": "Galle",
        "reported_destination": "Matara", "reported_fare": "250.00", "ticket_number": "A12345",
        "special_notes": "Reported journey from Galle to Matara.",
    }
    draft = new_draft(client, lists, **extra)
    for key, value in extra.items():
        assert str(draft[key]) in (value, "250.00", "250") if key == "reported_fare" else draft[key] == value
    again = client.get(f"{URL}/{draft['id']}").json()
    assert again["special_notes"] == extra["special_notes"] and again["reported_conductor_name"] == "Nimal"
    cleared = client.put(f"{URL}/{draft['id']}", json=form(lists)).json()  # a form without them clears them
    assert cleared["special_notes"] is None and cleared["reported_driver_name"] is None
    assert db.scalar(select(func.count()).select_from(Person)) == people_before  # a reported name is not a person record
    assert client.post(URL, json=form(lists, reported_fare="-5")).status_code == 422


def test_a_bus_that_is_not_on_record_is_forwarded_once_the_officer_chooses_the_area(client, db, lists):
    draft = new_draft(client, lists, vehicle_number="ZZ-9999", route_stand_id=None)
    assert draft["vehicle"] is None and draft["bus_verification"] == "not_found" and draft["area_id"] is None
    check = client.get(f"{URL}/{draft['id']}/forward-check").json()
    assert check["ready"] is False and "responsible area" in check["missing"]
    assert error_code(client.post(f"{URL}/{draft['id']}/forward")) == "missing_details"

    saved = client.put(f"{URL}/{draft['id']}", json=form(lists, vehicle_number="ZZ-9999", route_stand_id=None, area_id=lists.area.id))
    assert saved.status_code == 200 and saved.json()["area_name"] == lists.area.name
    sent = client.post(f"{URL}/{draft['id']}/forward").json()
    assert sent["status"] == "forwarded" and sent["vehicle_number"] == "ZZ-9999" and sent["vehicle"] is None
    assert sent["assigned_l2_name"] == "Ruwan Silva"
    row = db.get(Complaint, draft["id"])
    assert row.vehicle_id is None and row.vehicle_number_entered == "ZZ-9999"
    assert error_code(client.post(URL, json=form(lists, area_id=999999))) == "unknown_area"


def test_the_vehicles_area_wins_over_a_chosen_one_when_the_bus_is_on_record(client, db, lists):
    other = Area(name="Matara")
    db.add(other)
    db.commit()
    draft = new_draft(client, lists, area_id=other.id)
    assert draft["area_id"] == lists.area.id  # the registered area of the vehicle, never the request's


def test_duplicates_are_found_by_the_reported_number_when_the_bus_has_no_record(client, db, lists):
    kwargs = dict(vehicle_number="ZZ-9999", area_id=lists.area.id, subject="No ticket was issued")
    first = new_draft(client, lists, **kwargs)
    assert client.post(f"{URL}/{first['id']}/forward").status_code == 200
    second = new_draft(client, lists, **kwargs)
    found = client.get(f"{URL}/{second['id']}/duplicates").json()
    assert [c["id"] for c in found] == [first["id"]]
    other_bus = new_draft(client, lists, **{**kwargs, "vehicle_number": "ZZ-1111"})
    assert client.get(f"{URL}/{other_bus['id']}/duplicates").json() == []


def test_a_category_must_belong_to_the_selected_type(client, db, lists):
    conductor = target_id(db, "conductor")
    reckless = ComplaintCategory(name="Reckless Driving")
    db.add(reckless)
    db.flush()
    # A type with no links accepts every category, so the driver type gets its own to make the rule apply to it too.
    db.add_all([
        ComplaintCategoryTarget(category_id=lists.category.id, target_type_id=conductor),
        ComplaintCategoryTarget(category_id=reckless.id, target_type_id=lists.driver_target),
    ])
    db.commit()
    options = client.get(f"{URL}/options").json()
    assert next(c for c in options["categories"] if c["id"] == lists.category.id)["target_ids"] == [conductor]
    assert any(a["name"] == lists.area.name for a in options["areas"])
    wrong = client.post(URL, json=form(lists, target_type_id=lists.driver_target))
    assert wrong.status_code == 422 and error_code(wrong) == "invalid_category"
    assert client.post(URL, json=form(lists, target_type_id=conductor)).status_code == 201
