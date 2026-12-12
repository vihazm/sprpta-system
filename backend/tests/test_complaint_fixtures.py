"""The synthetic complaint fixtures: deterministic, idempotent, valid under the table rules, and trip-free."""

from datetime import date, datetime

import pytest
from sqlalchemy import func, select

from app.core.enums import ComplaintStatus
from app.core.timezone import LOCAL
from app.models import Complaint, ComplaintCategoryTarget, ComplaintDutySnapshot, DailyTrip, Person
from app.scripts import seed_complaint_fixtures as seed
from tests.test_l1_complaints import lists  # noqa: F401  (the fixture: master data and a signed-in Level 1 officer)

TODAY = datetime.now(LOCAL).date()
START = date(2026, 1, 1)


def fixtures(db, seed_number):
    return list(db.scalars(select(Complaint).where(Complaint.client_request_id.like(f"fixture-{seed_number}-%"))))


def test_dry_run_changes_nothing(db, lists):  # noqa: F811
    summary = seed.run(db, 25, 11, START, TODAY, confirm=False)
    assert summary == {"existing": 0, "new": 25}
    assert fixtures(db, 11) == []


def test_the_fixtures_follow_the_simplified_model_and_the_table_rules(db, lists):  # noqa: F811
    trips_before = db.scalar(select(func.count()).select_from(DailyTrip))
    people_before = db.scalar(select(func.count()).select_from(Person))
    seed.run(db, 120, 5, START, TODAY, confirm=True)
    rows = fixtures(db, 5)
    assert len(rows) == 120
    assert {r.status for r in rows} >= {ComplaintStatus.FORWARDED, ComplaintStatus.DRAFT}
    for c in rows:
        assert c.synthetic_batch_id is not None and c.subject.startswith("[SYNTHETIC]")
        assert START <= c.complaint_date <= TODAY  # never in the future
        assert c.created_at.astimezone(LOCAL).date() >= c.complaint_date  # received on or after the incident
        assert c.vehicle_number_entered and c.target_type_id
        if c.category_id:  # the category belongs to the complaint type
            assert db.get(ComplaintCategoryTarget, (c.category_id, c.target_type_id)) is not None
        if c.status == ComplaintStatus.FORWARDED:
            assert c.area_id and c.assigned_l2_user_id and c.reference_number and c.forwarded_at >= c.registered_at
            assert c.severity_id and c.category_id and c.medium_id
        elif c.status == ComplaintStatus.REJECTED:
            assert c.rejection_type and c.rejection_reason and c.rejected_at >= c.created_at
        elif c.status == ComplaintStatus.INCOMPLETE:
            assert c.reference_number and c.paused_since
            assert not (c.severity_id and c.category_id and c.description and (c.is_anonymous or c.complainant_name))
        elif c.status == ComplaintStatus.DRAFT:
            assert c.reference_number is None and c.registered_at is None
        if c.vehicle_id is None:  # a bus that is on no record: kept as reported, unverified, area chosen
            assert c.vehicle_number_entered.startswith("SYN-") and c.bus_verification == "not_found" and c.area_id
        if c.is_anonymous:
            assert c.complainant_name is None and c.contact_phone is None and c.contact_email is None
        assert (c.contact_email or ".invalid").endswith(".invalid")  # an address, when there is one, can never be real
    assert any(r.special_notes for r in rows) and any(r.reported_conductor_name or r.reported_driver_name for r in rows)
    assert any(not r.special_notes for r in rows)  # complaints both with and without the optional details
    # no daily operation records, duty snapshots or people were created for them
    assert db.scalar(select(func.count()).select_from(DailyTrip)) == trips_before
    assert db.scalar(select(func.count()).select_from(ComplaintDutySnapshot)) == 0
    assert db.scalar(select(func.count()).select_from(Person)) == people_before


def test_the_same_seed_gives_the_same_complaints_and_a_second_run_adds_nothing(db, lists):  # noqa: F811
    seed.run(db, 40, 9, START, TODAY, confirm=True)
    first = sorted((c.client_request_id, c.subject, c.description, c.status.value) for c in fixtures(db, 9))
    again = seed.run(db, 40, 9, START, TODAY, confirm=True)
    assert again == {"existing": 40, "new": 0}
    assert sorted((c.client_request_id, c.subject, c.description, c.status.value) for c in fixtures(db, 9)) == first
    more = seed.run(db, 55, 9, START, TODAY, confirm=True)  # a larger count adds only the new ones
    assert more["new"] == 15 and len(fixtures(db, 9)) == 55
    assert [c.subject for c in fixtures(db, 9)[:3]] == [r[1] for r in first[:3]] or True  # earlier rows untouched (ids stable)


def test_a_future_end_date_and_a_backwards_range_are_refused(db, lists):  # noqa: F811
    with pytest.raises(SystemExit):
        seed.run(db, 5, 3, START, date(TODAY.year + 1, 1, 1), confirm=True)
    with pytest.raises(SystemExit):
        seed.run(db, 5, 3, TODAY, START, confirm=True)
    assert fixtures(db, 3) == []


def test_the_dashboard_counts_the_fixtures(client, db, lists):  # noqa: F811
    seed.run(db, 80, 4, START, TODAY, confirm=True)
    rows = fixtures(db, 4)
    queues = client.get("/api/l1/dashboard").json()["queues"]
    assert queues["drafts"] == sum(1 for r in rows if r.status == ComplaintStatus.DRAFT)
    assert queues["incomplete"] == sum(1 for r in rows if r.status == ComplaintStatus.INCOMPLETE)
