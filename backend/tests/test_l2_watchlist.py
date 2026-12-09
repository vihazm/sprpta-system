"""The Level 2 repeat-offender watchlist (/api/l2/watchlist) and the hint on the case page."""

from datetime import timedelta

from app.core.enums import ComplaintStatus, DecisionAction, DecisionOutcome, VehicleType
from app.core.l2_limits import REPEAT_COMPLAINTS
from app.models import CaseDecision, ComplaintCategory, Vehicle
from tests.conftest import sign_in
from tests.test_l2_cases import URL, area, forwarded  # noqa: F401  (area is a fixture)

WATCHLIST = "/api/l2/watchlist"


def complaints(db, s, count: int, *, vehicle=None, age=timedelta(days=30), **changes):
    """`count` complaints that reached the area's officer, against the Galle bus unless another is given."""
    vehicle = vehicle or s.bus
    return [
        forwarded(db, s, vehicle=vehicle, age=age + timedelta(minutes=i), owner_person_id=vehicle.owner_person_id, **changes)
        for i in range(count)
    ]


def decide(db, s, case, outcome: DecisionOutcome, action: DecisionAction):
    case.status = ComplaintStatus.AWAITING_IMPLEMENTATION
    db.add(CaseDecision(complaint_id=case.id, decided_by_user_id=s.officer.id, action=action, outcome=outcome, reasoning="x"))
    db.commit()


def listed(client, kind="vehicles"):
    return client.get(WATCHLIST, params={"kind": kind}).json()


def test_only_area_officers_may_open_the_watchlist(client, db, area):
    client.post("/api/auth/logout")
    assert client.get(WATCHLIST).status_code == 401
    sign_in(client, "office@sprpta.test")
    assert client.get(WATCHLIST).status_code == 403
    assert client.get(f"{WATCHLIST}/1").status_code == 403


def test_a_bus_with_one_complaint_too_few_is_not_listed_and_the_fifth_lists_it(client, db, area):
    complaints(db, area, REPEAT_COMPLAINTS - 1)
    assert listed(client)["items"] == []
    complaints(db, area, 1, age=timedelta(days=5))
    body = listed(client)
    assert body["min_complaints"] == REPEAT_COMPLAINTS and body["months"] == 12
    assert [(r["name"], r["complaints"]) for r in body["items"]] == [("SP NB-2345", REPEAT_COMPLAINTS)]
    assert body["items"][0]["vehicle_type"] == "bus"


def test_a_complaint_outside_the_twelve_months_is_not_counted(client, db, area):
    complaints(db, area, REPEAT_COMPLAINTS - 1)
    complaints(db, area, 1, age=timedelta(days=400))  # more than 12 months old
    assert listed(client)["items"] == []
    complaints(db, area, 1, age=timedelta(days=330))  # just inside
    assert listed(client)["items"][0]["complaints"] == REPEAT_COMPLAINTS


def test_other_areas_complaints_and_unrouted_cases_are_not_counted(client, db, area):
    complaints(db, area, 3)
    complaints(db, area, 4, area=area.matara)  # the same bus, but cases the officer cannot open
    complaints(db, area, 3, status=ComplaintStatus.DRAFT)  # never reached Level 2
    assert listed(client)["items"] == []
    complaints(db, area, 2)
    assert listed(client)["items"][0]["complaints"] == 5  # only the area's own five


def test_complaints_with_no_recorded_owner_are_left_out_of_operators_and_counted_in_a_note(client, db, area):
    # The database never lets a case reach Level 2 without a matched bus, so only the owner can be missing.
    for i in range(6):
        forwarded(db, area, vehicle=area.other_bus, area=area.galle, age=timedelta(days=2 + i), owner_person_id=None)
    body = listed(client, "owners")
    assert body["items"] == [] and body["unmatched"] == 6
    assert listed(client)["unmatched"] == 0  # every routed case has a bus
    assert [r["name"] for r in listed(client)["items"]] == ["SP NC-1111"]  # six complaints against that bus


def test_a_row_shows_the_outcomes_actions_latest_and_most_common_category(client, db, area):
    other = ComplaintCategory(name="Overcharging")
    db.add(other)
    db.commit()
    cases = complaints(db, area, 6)
    cases[5].category_id = other.id
    for case, outcome, action in (
        (cases[0], DecisionOutcome.SUBSTANTIATED, DecisionAction.WARNING),
        (cases[1], DecisionOutcome.SUBSTANTIATED, DecisionAction.WARNING),
        (cases[2], DecisionOutcome.SUBSTANTIATED, DecisionAction.FINE),
        (cases[3], DecisionOutcome.NOT_SUBSTANTIATED, DecisionAction.NO_ACTION),
    ):
        decide(db, area, case, outcome, action)
    row = listed(client)["items"][0]
    assert row["complaints"] == 6 and row["substantiated"] == 3
    assert row["top_category"] == "Reckless driving"
    assert row["actions"] == [{"action": "warning", "count": 2}, {"action": "fine", "count": 1}]  # no "no action"
    assert row["latest"] is not None


def test_operators_are_grouped_by_owner_across_their_buses(client, db, area):
    second = Vehicle(
        vehicle_number="SP NB-7777", vehicle_type=VehicleType.BUS, registered_area_id=area.galle.id,
        owner_person_id=area.bus.owner_person_id,
    )
    db.add(second)
    db.commit()
    complaints(db, area, 3)
    complaints(db, area, 2, vehicle=second)
    assert listed(client)["items"] == []  # no single bus has five
    owners = listed(client, "owners")["items"]
    assert [(r["name"], r["complaints"], r["buses"]) for r in owners] == [("Nimal Perera", 5, 2)]
    assert owners[0]["vehicle_type"] is None


def test_the_cases_behind_a_row_are_listed_and_only_for_a_listed_one(client, db, area):
    cases = complaints(db, area, REPEAT_COMPLAINTS)
    behind = client.get(f"{WATCHLIST}/{area.bus.id}").json()
    assert behind["name"] == "SP NB-2345"
    assert [c["id"] for c in behind["items"]] == [c.id for c in cases]  # newest first: the first was made newest
    assert behind["items"][0]["reference_number"] == cases[0].reference_number
    owner = client.get(f"{WATCHLIST}/owners/{area.bus.owner_person_id}")
    assert owner.status_code == 200 and len(owner.json()["items"]) == REPEAT_COMPLAINTS
    assert client.get(f"{WATCHLIST}/{area.other_bus.id}").status_code == 404  # not on the watchlist
    assert client.get(f"{WATCHLIST}/owners/999999").json()["detail"]["code"] == "not_on_watchlist"


def test_the_case_page_hints_only_when_the_bus_is_on_the_watchlist(client, db, area):
    cases = complaints(db, area, REPEAT_COMPLAINTS - 1)
    assert client.get(f"{URL}/{cases[0].id}").json()["watchlist"] is None  # four: no hint
    fifth = complaints(db, area, 1, age=timedelta(days=3))[0]
    decide(db, area, cases[1], DecisionOutcome.SUBSTANTIATED, DecisionAction.FINE)
    hint = client.get(f"{URL}/{fifth.id}").json()["watchlist"]
    assert hint == {
        "vehicle_id": area.bus.id, "vehicle_number": "SP NB-2345", "complaints": 5, "substantiated": 1, "months": 12,
    }
    other = forwarded(db, area, vehicle=area.other_bus)  # a bus with a single complaint
    assert client.get(f"{URL}/{other.id}").json()["watchlist"] is None
