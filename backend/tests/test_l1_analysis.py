import pytest

from app.core.roles import UserRole
from app.models import ComplaintCategory
from tests.conftest import make_user, sign_in

URL = "/api/l1/analysis"

TEXT = (
    "The conductor of bus ND-7782 was rude and shouted at me on 2026-12-10 at 7:30 pm. "
    "He also took Rs. 1,200 for a 400 ticket. Call me on 0771234567."
)


@pytest.fixture
def signed_in(db, client):
    make_user(db, "office@sprpta.test", UserRole.L1)
    db.add_all([ComplaintCategory(name="Staff behaviour"), ComplaintCategory(name="Overcharging")])
    db.commit()
    sign_in(client, "office@sprpta.test")


def test_only_level_one_may_analyse(client, db):
    assert client.post(f"{URL}/text", json={"text": "x"}).status_code == 401
    make_user(db, "admin@sprpta.test", UserRole.ADMIN)
    sign_in(client, "admin@sprpta.test")
    assert client.post(f"{URL}/text", json={"text": "x"}).status_code == 403


def test_text_values_come_from_the_text_with_evidence(client, signed_in):
    body = client.post(f"{URL}/text", json={"text": TEXT}).json()
    assert body["engine"] == "rule-based"
    assert body["extracted"]["bus_number"] == "ND-7782"
    assert body["extracted"]["incident_date"] == "2026-12-10"
    assert body["extracted"]["incident_time"] == "19:30"
    assert body["extracted"]["mobile"] == "0771234567"
    assert body["language"] == "English"
    assert body["category"]["value"] in {"Staff behaviour", "Overcharging"}
    quotes = {e["field"]: e["quote"] for e in body["evidence"]}
    assert quotes["bus_number"] == "ND-7782"
    assert "confidence" not in body


def test_missing_values_stay_empty_and_are_listed(client, signed_in):
    body = client.post(f"{URL}/text", json={"text": "The bus was dirty and nobody cared."}).json()
    assert body["extracted"]["bus_number"] is None
    assert body["extracted"]["incident_date"] is None
    assert body["status"] == "partial"
    assert "Bus registration number" in body["missing"]
    assert "Incident date" in body["missing"]


def test_two_buses_are_a_conflict_not_a_guess(client, signed_in):
    body = client.post(f"{URL}/text", json={"text": "Bus NB-1111 or maybe NB-2222 overcharged me."}).json()
    assert body["conflicts"]


def test_a_future_date_is_not_an_incident_date(client, signed_in):
    body = client.post(f"{URL}/text", json={"text": "It will happen on 2099-01-01."}).json()
    assert body["extracted"]["incident_date"] is None


def test_language_is_detected(client, signed_in):
    assert client.post(f"{URL}/text", json={"text": "බස් රථය ප්‍රමාද විය"}).json()["language"] == "Sinhala"
    assert client.post(f"{URL}/text", json={"text": "bus was late බස් රථය ප්‍රමාද විය"}).json()["language"] == "Mixed"


def test_email_keeps_received_date_apart_from_incident_date(client, signed_in):
    raw = (
        "From: Nimal <nimal@example.com>\r\nSubject: Complaint\r\nDate: Fri, 11 Dec 2026 09:00:00 +0530\r\n"
        "Message-ID: <abc@example.com>\r\nContent-Type: text/plain\r\n\r\n"
        "Bus ND-7782 overcharged me on 2026-12-10.\r\n"
    )
    body = client.post(f"{URL}/email", data={"raw": raw}).json()
    assert body["subject"] == "Complaint"
    assert body["received"].startswith("2026-12-11")
    assert body["analysis"]["extracted"]["incident_date"] == "2026-12-10"
    assert body["analysis"]["extracted"]["email"] == "nimal@example.com"
    assert body["message_id"] == "<abc@example.com>"


def test_email_upload_and_garbage(client, signed_in):
    r = client.post(f"{URL}/email", files={"file": ("a.eml", b"not an email at all", "message/rfc822")})
    assert r.status_code == 422
    assert client.post(f"{URL}/email").status_code == 422


def test_image_must_be_jpg_or_png_and_never_pretends_to_read(client, signed_in):
    r = client.post(f"{URL}/image", files={"file": ("a.jpg", b"GIF89a....", "image/jpeg")})
    assert r.status_code == 415
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 20
    r = client.post(f"{URL}/image", files={"file": ("a.png", png, "image/png")})
    assert r.status_code in (503, 422)  # 503 when no OCR engine is installed; never a made-up success
    assert client.get(f"{URL}/status").json()["image"] in (True, False)


def test_a_date_is_not_read_as_a_bus_number(client, signed_in):
    body = client.post(f"{URL}/text", json={"text": "Bus ND-7782 was late on 2026-12-10."}).json()
    assert body["extracted"]["bus_number"] == "ND-7782"
    assert body["conflicts"] == []


def test_directory_lists_only_drivers_or_conductors_read_only(client, db, signed_in):
    from app.core.enums import PersonType
    from app.models import Person

    db.add_all(
        [
            Person(full_name="Kamal Perera", person_type=PersonType.DRIVER, phone="0771111111"),
            Person(full_name="Sunil Silva", person_type=PersonType.CONDUCTOR, phone="0772222222"),
            Person(full_name="Retired Driver", person_type=PersonType.DRIVER, is_active=False),
            Person(full_name="Owner Person", person_type=PersonType.OWNER),
        ]
    )
    db.commit()
    url = "/api/l1/complaints/lookup/directory"
    drivers = client.get(url, params={"person_type": "driver"}).json()
    assert [p["full_name"] for p in drivers["items"]] == ["Kamal Perera"] and drivers["total"] == 1
    assert client.get(url, params={"person_type": "conductor", "search": "0772"}).json()["items"][0]["full_name"] == "Sunil Silva"
    assert client.get(url, params={"person_type": "owner"}).status_code == 422
    assert client.post(url, params={"person_type": "driver"}).status_code == 405  # nothing can be added or changed


def test_written_month_dates_are_read_and_a_future_one_is_not(client, signed_in):
    for text, expected in (
        ("Bus ND-7782 on 15 January 2026 was late.", "2026-01-15"),
        ("Bus ND-7782 on 3rd Feb 2026 was late.", "2026-02-03"),
        ("Bus ND-7782 on March 9, 2026 was late.", "2026-03-09"),
    ):
        assert client.post(f"{URL}/text", json={"text": text}).json()["extracted"]["incident_date"] == expected
    future = client.post(f"{URL}/text", json={"text": "Bus ND-7782 on 15 January 2099 was late."}).json()
    assert future["extracted"]["incident_date"] is None
