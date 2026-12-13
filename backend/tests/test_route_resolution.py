"""Bus number -> registered route -> responsible district -> Level 2 officer, for manual entry, the AI readers and forwarding."""

from datetime import date, timedelta

import pytest
from sqlalchemy import select

from app.core.enums import PlaceKind, VehicleType
from app.core.roles import UserRole
from app.models import Area, AuditLog, Permit, RouteAuthorization, RouteStand, Vehicle
from app.services import intake_service, route_resolution_service as resolver
from tests.conftest import make_user
from tests.test_l1_complaints import URL, TODAY, error_code, form, lists, new_draft  # noqa: F401  (lists is a fixture)


@pytest.fixture
def world(db, lists):
    """Galle and Matara, a route in each, a Matara officer, and buses on those routes."""
    matara = Area(name="Matara")
    db.add(matara)
    db.flush()
    lists.matara = matara
    lists.matara_officer = make_user(db, "mat@sprpta.test", UserRole.L2, area_id=matara.id, full_name="Matara Officer")
    lists.galle_route = RouteStand(kind=PlaceKind.ROUTE, name="2 Galle - Matara", area_id=lists.area.id)
    lists.matara_route = RouteStand(kind=PlaceKind.ROUTE, name="31 Matara - Tangalle", area_id=matara.id)
    lists.no_area_route = RouteStand(kind=PlaceKind.ROUTE, name="77 Unassigned", area_id=None)
    db.add_all([lists.galle_route, lists.matara_route, lists.no_area_route])
    db.flush()

    def bus(number, *routes, area=lists.area):
        v = Vehicle(vehicle_number=number, vehicle_type=VehicleType.BUS, registered_area_id=area.id)
        db.add(v)
        db.flush()
        for i, route in enumerate(routes):
            db.add(Permit(permit_number=f"{number}-{i}", vehicle_id=v.id, route_stand_id=route.id))
        db.flush()
        return v

    lists.one = bus("WP AA-1111", lists.galle_route)
    lists.two = bus("WP BB-2222", lists.galle_route, lists.matara_route)
    lists.bare = bus("WP CC-3333")
    lists.orphan = bus("WP DD-4444", lists.no_area_route)
    # a Matara-registered bus whose route belongs to Galle: the route decides, not the registration
    lists.cross = bus("WP EE-5555", lists.galle_route, area=matara)
    lists.plate = bus("ND-5555", lists.galle_route, area=matara)  # a plate the text reader recognises (letters and four digits)
    db.commit()
    return lists


def test_a_valid_number_gives_route_number_route_name_district_and_officer(db, world):
    r = resolver.resolve(db, " wp aa-1111 ", date.today())
    assert r.status == "ok" and r.vehicle_id == world.one.id
    assert (r.route.route_number, r.route.route_name) == ("2", "2 Galle - Matara")
    assert (r.area_id, r.area_name, r.officer_name) == (world.area.id, "Galle", "Ruwan Silva")


def test_the_district_comes_from_the_route_not_from_the_number_or_the_registration(db, world):
    r = resolver.resolve(db, "WP EE-5555")
    assert r.status == "ok" and r.area_name == "Galle"  # registered in Matara, route in Galle


@pytest.mark.parametrize("text", ["", "   ", "!!", "a", "NB 23 45 !"])
def test_an_invalid_number_is_reported_as_invalid(db, world, text):
    assert resolver.resolve(db, text).status == "invalid_number"


def test_an_unknown_number_is_reported_without_inventing_a_route(db, world):
    r = resolver.resolve(db, "ZZ-0000")
    assert r.status == "vehicle_not_found" and r.route is None and r.area_id is None and r.candidates == []


def test_a_bus_without_a_route_and_a_route_without_a_district_are_reported(db, world):
    assert resolver.resolve(db, "WP CC-3333").status == "no_route"
    r = resolver.resolve(db, "WP DD-4444")
    assert r.status == "no_district" and r.route.route_name == "77 Unassigned" and r.area_id is None


def test_several_routes_need_a_choice_and_a_choice_resolves_them(db, world):
    r = resolver.resolve(db, "WP BB-2222")
    assert r.status == "multiple_routes" and len(r.candidates) == 2 and r.area_id is None
    chosen = resolver.resolve(db, "WP BB-2222", route_stand_id=world.matara_route.id)
    assert chosen.status == "ok" and chosen.area_name == "Matara" and chosen.officer_name == "Matara Officer"
    other = resolver.resolve(db, "WP BB-2222", route_stand_id=world.no_area_route.id)  # not one of its routes
    assert other.status == "multiple_routes"


def test_a_dated_route_authorization_applies_only_in_its_period(db, world):
    day = date.today() - timedelta(days=10)
    db.add(RouteAuthorization(vehicle_id=world.one.id, route_stand_id=world.matara_route.id, valid_from=day - timedelta(days=5), valid_to=day, reason="relief"))
    db.commit()
    during = resolver.resolve(db, "WP AA-1111", day - timedelta(days=1))
    after = resolver.resolve(db, "WP AA-1111", day + timedelta(days=3))
    assert during.status == "multiple_routes" and {c.source for c in during.candidates} == {"permit", "authorization"}
    assert after.status == "ok" and after.area_name == "Galle"


def test_the_lookup_endpoint_is_read_only_and_for_level_one(client, db, world):
    r = client.get(f"{URL}/lookup/route", params={"number": "WP AA-1111", "on": TODAY})
    assert r.status_code == 200 and r.json()["area_name"] == "Galle" and r.json()["route"]["route_number"] == "2"
    assert client.get(f"{URL}/lookup/route", params={"number": "nope-0"}).json()["status"] == "vehicle_not_found"
    client.post("/api/auth/logout")
    assert client.get(f"{URL}/lookup/route", params={"number": "WP AA-1111"}).status_code == 401


def test_a_wrong_district_is_refused_with_the_correct_one_named(client, db, world):
    r = client.post(URL, json=form(world, vehicle_number="WP AA-1111", route_stand_id=None, area_id=world.matara.id))
    assert r.status_code == 422 and error_code(r) == "district_mismatch"
    assert "correct district is Galle" in r.json()["detail"]["message"]
    ok = client.post(URL, json=form(world, vehicle_number="WP AA-1111", route_stand_id=None, area_id=world.area.id))
    assert ok.status_code == 201 and ok.json()["area_id"] == world.area.id


def test_the_verified_route_and_district_are_saved_and_the_officer_receives_it(client, db, world):
    draft = new_draft(client, world, vehicle_number="WP EE-5555", route_stand_id=world.matara_route.id, area_id=None)
    assert draft["area_id"] == world.area.id and draft["route_stand_id"] == world.galle_route.id
    sent = client.post(f"{URL}/{draft['id']}/forward")
    assert sent.status_code == 200 and sent.json()["assigned_l2_name"] == "Ruwan Silva"
    audit = db.scalars(select(AuditLog).where(AuditLog.action == "complaint.forward")).one()
    assert audit.details["area_id"] == world.area.id and audit.details["route_stand_id"] == world.galle_route.id


def test_a_bus_on_two_routes_in_different_districts_cannot_be_forwarded_until_one_is_chosen(client, db, world):
    draft = new_draft(client, world, vehicle_number="WP BB-2222", route_stand_id=None, area_id=None)
    assert draft["route_stand_id"] is None
    stuck = client.post(f"{URL}/{draft['id']}/forward")
    assert stuck.status_code == 409 and error_code(stuck) == "route_ambiguous"
    fixed = client.put(f"{URL}/{draft['id']}", json=form(world, vehicle_number="WP BB-2222", route_stand_id=world.matara_route.id, area_id=None))
    assert fixed.json()["area_id"] == world.matara.id
    assert client.post(f"{URL}/{draft['id']}/forward").json()["assigned_l2_name"] == "Matara Officer"


def test_a_district_without_an_officer_keeps_the_complaint_in_that_district_and_does_not_forward(client, db, world):
    db.delete(world.matara_officer)
    db.commit()
    draft = new_draft(client, world, vehicle_number="WP BB-2222", route_stand_id=world.matara_route.id, area_id=None)
    assert draft["area_id"] == world.matara.id
    r = client.post(f"{URL}/{draft['id']}/forward")
    assert r.status_code == 409 and error_code(r) == "no_officer"
    assert client.get(f"{URL}/{draft['id']}").json()["area_id"] == world.matara.id


def test_a_bus_without_a_registered_route_keeps_the_registered_district(client, db, world):
    draft = new_draft(client, world, vehicle_number="WP CC-3333", route_stand_id=None, area_id=None)
    assert draft["area_id"] == world.area.id


def test_the_ai_readers_fill_route_and_district_from_the_records(db, world):
    text = "On 2026-01-15 I travelled on bus ND-5555 and was overcharged Rs. 250. My name is Kamala, 0771234567."
    data = intake_service.run_pipeline(db, text).data
    assert data["verified_route_name"] == "2 Galle - Matara" and data["verified_area_name"] == "Galle" and data["route_status"] == "ok"
    email = intake_service.run_pipeline(db, "Bus ND-5555 overcharged me on 2026-01-15.", header_email="a@example.com").data
    assert email["verified_area_name"] == "Galle"  # the same service serves email and image text


def test_an_ai_route_that_disagrees_with_the_records_is_warned_about_and_the_records_win(db, world):
    warnings: list[str] = []
    data = {"bus_number": "WP AA-1111", "incident_date": "2026-01-15", "reported_route_name": "Colombo - Kandy", "reported_route_number": "99"}
    intake_service._verify_route(db, data, warnings)
    assert data["verified_area_name"] == "Galle" and data["verified_route_name"] == "2 Galle - Matara"
    assert len(warnings) == 1 and "registered route" in warnings[0]
    clean: list[str] = []
    intake_service._verify_route(db, {"bus_number": "WP AA-1111", "reported_route_number": "2"}, clean)
    assert clean == []


def test_an_unknown_bus_still_lets_the_officer_choose_the_district(client, db, world):
    draft = new_draft(client, world, vehicle_number="ZZ-9999", route_stand_id=None, area_id=world.matara.id)
    assert draft["area_id"] == world.matara.id and draft["bus_verification"] == "not_found"
