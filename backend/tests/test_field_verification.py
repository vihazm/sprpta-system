"""Field statuses: green from the records, blue extracted, yellow review, red invalid, gray missing. No invented percentages."""

from datetime import date, timedelta

import pytest

from app.core.enums import PersonType, PlaceKind
from app.models import Area, Permit, Person, RouteStand
from app.services import field_verification_service as fv
from tests.test_l1_complaints import URL, lists  # noqa: F401  (lists is a fixture)

TODAY = date.today().isoformat()


@pytest.fixture
def world(db, lists):
    lists.matara = Area(name="Matara")
    db.add(lists.matara)
    lists.galle_route = RouteStand(kind=PlaceKind.ROUTE, name="2 Galle - Matara", area_id=lists.area.id)
    db.add(lists.galle_route)
    db.flush()
    db.query(Permit).filter_by(vehicle_id=lists.vehicle.id).update({"route_stand_id": lists.galle_route.id})
    db.add_all([Person(full_name="Nimal Silva", person_type=PersonType.CONDUCTOR)])
    db.commit()
    return lists


def statuses(db, **values):
    return {k: v.status for k, v in fv.verify(db, values).items()}


def test_a_complete_valid_complaint_is_green_where_the_records_confirm_it(db, world):
    got = fv.verify(db, dict(name="Kamala", mobile="0771234567", email="k@example.lk", vehicle_number="sp nb-2345", incident_date=TODAY,
                              incident_location="Galle stand", area_id=world.area.id, category_id=world.category.id, severity_id=world.severity.id,
                              description="The conductor asked for double the fare and did not give a ticket."))
    assert {k: v.status for k, v in got.items()} == {
        "complainant_name": "extracted", "mobile": "extracted", "email": "extracted", "bus_number": "verified", "incident_date": "extracted",
        "incident_location": "extracted", "route": "verified", "district": "verified", "category": "verified", "priority": "verified",
        "description": "extracted", "driver_name": "missing", "conductor_name": "missing",
    }
    assert "2 Galle - Matara" in got["route"].message and "confidence" not in str(got).lower() and "%" not in str(got)


def test_a_wrong_district_is_red_and_names_the_right_one(db, world):
    got = fv.verify(db, dict(vehicle_number="SP NB-2345", incident_date=TODAY, area_id=world.matara.id))
    assert got["district"].status == "invalid" and "correct district is Galle" in got["district"].message


@pytest.mark.parametrize("field,value,status", [
    ("mobile", "12345", "invalid"), ("mobile", "+94 77 123 4567", "extracted"), ("email", "not-an-email", "invalid"),
    ("incident_date", (date.today() + timedelta(days=2)).isoformat(), "invalid"), ("incident_date", "2026-13-40", "invalid"),
    ("incident_date", "", "missing"),
])
def test_formats_and_dates_are_validated(db, world, field, value, status):
    assert statuses(db, **{field: value})[{"mobile": "mobile", "email": "email", "incident_date": "incident_date"}[field]] == status


def test_bus_number_cases(db, world):
    assert statuses(db, vehicle_number="")["bus_number"] == "missing"
    assert statuses(db, vehicle_number="!!")["bus_number"] == "invalid"
    unknown = fv.verify(db, dict(vehicle_number="ZZ-0000", area_id=world.area.id))
    assert unknown["bus_number"].status == "review" and unknown["route"].status == "missing" and unknown["district"].status == "review"


def test_a_bus_without_a_route_asks_for_review_not_a_made_up_route(db, world):
    db.query(Permit).update({"route_stand_id": None})
    db.commit()
    got = fv.verify(db, dict(vehicle_number="SP NB-2345", incident_date=TODAY))
    assert got["bus_number"].status == "verified" and got["route"].status == "review" and got["district"].status == "review"


def test_suggestions_are_yellow_until_the_officer_chooses(db, world):
    got = fv.verify(db, dict(category_id=world.category.id, category_suggested=True, severity_id=world.severity.id, priority_suggested=True))
    assert got["category"].status == "review" and got["priority"].status == "review"


def test_a_person_name_is_never_attributed_from_the_name_alone(db, world):
    got = fv.verify(db, dict(conductor_name="nimal silva", driver_name="Somebody Else"))
    assert got["conductor_name"].status == "review" and "nobody is linked" in got["conductor_name"].message
    assert got["driver_name"].status == "extracted" and "No registered person" in got["driver_name"].message


def test_anonymous_and_short_descriptions(db, world):
    assert statuses(db, anonymous=True)["complainant_name"] == "extracted"
    assert statuses(db, name="")["complainant_name"] == "missing"
    assert statuses(db, description="Rude.")["description"] == "review"


def test_the_endpoint_returns_every_field_for_level_one_only(client, db, world):
    r = client.post(f"{URL}/verify-fields", json={"vehicle_number": "SP NB-2345", "incident_date": TODAY})
    assert r.status_code == 200 and list(r.json()) == [k for k, _ in fv.FIELDS] and r.json()["bus_number"]["status"] == "verified"
    assert client.post(f"{URL}/verify-fields", json={"incident_date": TODAY, "mobile": "x" * 500}).status_code == 422
    client.post("/api/auth/logout")
    assert client.post(f"{URL}/verify-fields", json={}).status_code == 401
