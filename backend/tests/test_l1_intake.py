from datetime import date

import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.enums import VehicleType
from app.core.roles import UserRole
from app.models import AuditLog, ComplaintCategory, ComplaintIntake, IntakeCorrection, IntakeReading, Vehicle
from app.services import ai_adapter, intake_reader
from tests.conftest import make_user, sign_in

URL = "/api/l1/intake"
COMPLAINTS = "/api/l1/complaints"
MESSAGE = (
    "On 2026-03-05 at 7.30 am the bus SP NB-2345 on route no 350 from Galle to Matara charged me Rs. 1,150. "
    "Ticket no AB-7781. The conductor named Sunil overcharged me. Call me on 077 123 4567."
)
EMAIL = (
    b"From: Kamala Fernando <Kamala@Example.lk>\r\n"
    b"Subject: Overcharged on the bus\r\n"
    b"Date: Fri, 06 Mar 2026 09:00:00 +0530\r\n"
    b"Message-ID: <abc@example.lk>\r\n"
    b"Content-Type: text/plain; charset=utf-8\r\n\r\n"
    b"The bus SP NB-2345 overcharged me yesterday.\r\n"
)


@pytest.fixture
def setup(db, client, galle) -> dict:
    officer = make_user(db, "office@sprpta.test", UserRole.L1)
    category = ComplaintCategory(name="Overcharging")
    db.add_all([category, Vehicle(vehicle_number="SP NB-2345", vehicle_type=VehicleType.BUS, registered_area_id=galle.id)])
    db.commit()
    sign_in(client, "office@sprpta.test")
    return {"category": category.id, "officer": officer}


def send_email(client, content: bytes):
    return client.post(f"{URL}/email", files={"file": ("mail.eml", content, "message/rfc822")})


def analyze(client, text=MESSAGE, **body) -> dict:
    response = client.post(f"{URL}/text", json={"text": text, **body})
    assert response.status_code == 201, response.text
    return response.json()


def draft(client, **fields) -> int:
    response = client.post(COMPLAINTS, json=fields)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_reads_only_what_is_written(client, setup):
    result = analyze(client)

    assert result["reader"] == "pattern" and result["version"] == 1
    assert result["fields"] == {
        "vehicle_number": "SP NB-2345", "date": "2026-03-05", "incident_time": "07:30", "mobile": "+94771234567",
        "category_id": setup["category"],
        "description": MESSAGE, "conductor_name": "Sunil", "route_number": "350", "origin": "Galle",
        "destination": "Matara", "fare": "1150", "ticket_number": "AB-7781",
        "subject": "On 2026-03-05 at 7.30 am the bus SP NB-2345 on route no 350 from Galle to Matara charged me Rs. 1,150.",
    }


def test_unwritten_values_stay_empty_and_no_complaint_is_made(client, db, setup):
    result = analyze(client, "The bus was bad on 5 March.")

    assert set(result["fields"]) == {"subject", "description"}
    assert client.get(COMPLAINTS).json()["total"] == 0


@pytest.mark.parametrize(
    ("text", "expected"),
    [("on 05/03/2026", "2026-03-05"), ("5th March 2026", "2026-03-05"), ("March 5, 2026", "2026-03-05"),
     ("31/02/2026", None), ("on 5 March", None), ("on 2030-01-01", None)],
)
def test_dates(text, expected):
    assert intake_reader.find_date(text, date(2026, 12, 1)) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [("at 7 pm", "19:00"), ("at 12.15 a.m.", "00:15"), ("at 17:45", "17:45"), ("version 10.20", None)],
)
def test_times(text, expected):
    assert intake_reader.find_time(text) == expected


def test_a_bus_number_joined_to_a_sinhala_word_is_read_whole(client, setup):
    assert analyze(client, "දිනSP NB-2345බසය")["fields"]["vehicle_number"] == "SP NB-2345"


def test_email_headers_are_read_and_the_original_is_kept_exactly(client, db, setup):
    response = send_email(client, EMAIL)
    assert response.status_code == 201, response.text
    result = response.json()

    assert result["received_on"] == "2026-03-06"
    assert result["fields"]["name"] == "Kamala Fernando"
    assert result["fields"]["email"] == "kamala@example.lk"
    assert result["fields"]["subject"] == "Overcharged on the bus"
    assert "date" not in result["fields"]  # the date received is not the incident date
    assert db.scalar(select(ComplaintIntake.original)) == EMAIL


def test_the_same_email_is_refused_twice_by_content_or_message_id(client, setup):
    assert send_email(client, EMAIL).status_code == 201
    changed = EMAIL.replace(b"yesterday", b"today")
    for content in (EMAIL, changed):
        again = send_email(client, content)
        assert again.status_code == 409 and again.json()["detail"]["code"] == "already_imported"


def test_text_without_headers_is_not_an_email(client, setup):
    assert send_email(client, b"just some words").status_code == 422


def test_a_large_email_is_accepted_up_to_the_limit(client, setup):
    assert send_email(client, EMAIL + b"x" * 2_000_000).status_code == 201
    assert send_email(client, EMAIL + b"x" * 10_500_000).status_code == 413


def test_reading_again_adds_a_version_and_keeps_the_old_one(client, db, setup):
    first = analyze(client)
    second = client.post(f"{URL}/{first['id']}/reanalyze").json()

    assert second["version"] == 2
    assert len(db.scalars(select(IntakeReading)).all()) == 2
    actions = db.scalars(select(AuditLog.action).where(AuditLog.entity_type == "complaint_intakes")).all()
    assert actions == ["intake.analyze", "intake.reanalyze"]


def test_corrections_are_recorded_once_and_survive_a_new_reading(client, db, setup):
    result = analyze(client)
    fields = result["fields"]
    body = {
        "vehicle_number": "spnb2345", "complaint_date": fields["date"], "incident_time": "07:30",
        "mobile": "0771234567", "category_id": fields["category_id"], "subject": "Overcharged",
        "description": fields["description"],
        "reported": {
            "conductor_name": "Sunil", "route_number": "350", "origin": "Galle", "destination": "Matara",
            "fare": "1150.00", "ticket_number": "AB-7781",
        },
    }
    complaint = draft(client, **body)

    for _ in range(2):  # saving again records nothing new
        assert client.post(f"{URL}/{result['id']}/link", json={"complaint_id": complaint}).status_code == 204
    client.post(f"{URL}/{result['id']}/reanalyze")

    corrections = db.scalars(select(IntakeCorrection)).all()
    assert [(c.field, c.corrected_value, c.corrected_by_user_id) for c in corrections] == [
        ("subject", "Overcharged", setup["officer"].id)
    ]


def test_a_correction_made_when_the_draft_is_saved_later_is_recorded(client, db, setup):
    result = analyze(client, "The bus was late.")
    complaint = draft(client, subject=result["fields"]["subject"], description=result["fields"]["description"])
    client.post(f"{URL}/{result['id']}/link", json={"complaint_id": complaint})
    assert db.scalars(select(IntakeCorrection)).all() == []

    client.put(f"{COMPLAINTS}/{complaint}", json={"subject": "Bus late at Galle", "description": "The bus was late."})

    assert [c.corrected_value for c in db.scalars(select(IntakeCorrection))] == ["Bus late at Galle"]


def test_a_reading_is_used_for_one_complaint_only(client, setup):
    result = analyze(client)
    first, second = draft(client), draft(client)

    assert client.post(f"{URL}/{result['id']}/link", json={"complaint_id": first}).status_code == 204
    refused = client.post(f"{URL}/{result['id']}/link", json={"complaint_id": second})
    assert refused.status_code == 409 and refused.json()["detail"]["code"] == "already_linked"
    assert client.get(URL).json() == []


def test_officers_see_only_their_own_readings(client, db, setup):
    result = analyze(client)
    client.post("/api/auth/logout")
    make_user(db, "other@sprpta.test", UserRole.L1)
    sign_in(client, "other@sprpta.test")

    assert client.get(URL).json() == []
    assert client.get(f"{URL}/{result['id']}").status_code == 404
    assert client.post(f"{URL}/{result['id']}/reanalyze").status_code == 404


def test_only_level_one(client, db, setup):
    client.post("/api/auth/logout")
    make_user(db, "chair@sprpta.test", UserRole.L3)
    sign_in(client, "chair@sprpta.test")
    assert client.get(f"{URL}/capabilities").status_code == 403


def test_the_text_limit(client, setup):
    assert client.post(f"{URL}/text", json={"text": "x" * 20_001}).status_code == 422
    assert client.post(f"{URL}/text", json={"text": "   "}).status_code == 422


# ---------------------------------------------------------------- photo without the language files


def test_photo_says_when_it_is_not_set_up(client, setup, monkeypatch):
    monkeypatch.setattr(settings, "tessdata_prefix", "")
    assert client.get(f"{URL}/capabilities").json() == {"photo_languages": [], "model": False}
    photo = client.post(f"{URL}/photo", files={"file": ("a.png", b"\x89PNG\r\n\x1a\n", "image/png")})
    assert photo.status_code == 503


# ---------------------------------------------------------------- the optional model (a stand-in, never a real one)


def test_model_values_are_kept_only_when_written_in_the_text(client, setup, monkeypatch):
    answer = dict.fromkeys(intake_reader._TEXT_KEYS, "")
    answer |= {"driver_name": "Sunil", "conductor_name": "Invented Person", "category": "Made up", "fare": "999"}
    monkeypatch.setattr(settings, "ai_intake_enabled", True)
    monkeypatch.setattr(ai_adapter, "chat_json", lambda *args: answer)

    result = analyze(client)

    assert result["reader"] == "model"
    assert result["fields"]["driver_name"] == "Sunil"
    assert result["fields"]["conductor_name"] == "Sunil"  # the pattern's value stands
    assert result["fields"]["fare"] == "1150"
    assert result["fields"]["category_id"] == setup["category"]


def test_word_patterns_are_used_when_the_model_fails(client, setup, monkeypatch):
    def unavailable(*args):
        raise ai_adapter.AiUnavailable("down")

    monkeypatch.setattr(settings, "ai_intake_enabled", True)
    monkeypatch.setattr(ai_adapter, "chat_json", unavailable)

    result = analyze(client)

    assert result["reader"] == "pattern" and result["fields"]["fare"] == "1150"
