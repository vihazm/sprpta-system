from datetime import datetime, timedelta
from itertools import count

import pytest

from app.core.enums import ComplaintStatus, DecisionAction, DecisionOutcome, VehicleType
from app.core.roles import UserRole
from app.core.timezone import LOCAL
from app.models import CaseDecision, Complaint, ComplaintCategory, ComplaintMedium, Severity, Vehicle
from tests.conftest import make_user, sign_in

URL = "/api/l1/complaints/lookup/bus-history"


@pytest.fixture
def bus(db, client, galle):
    """A bus, and a way to add an earlier complaint about it."""
    officer = make_user(db, "ruwan@sprpta.test", UserRole.L2, area_id=galle.id)
    make_user(db, "office@sprpta.test", UserRole.L1)
    vehicle = Vehicle(vehicle_number="SP NB-2345", vehicle_type=VehicleType.BUS, registered_area_id=galle.id)
    medium = ComplaintMedium(name="WhatsApp")
    category = ComplaintCategory(name="Overcharging")
    levels = {
        name: Severity(name=name, rank=rank, forward_days=1, decide_days=3, close_days=7, rating_weight=1)
        for rank, name in enumerate(("Critical", "High", "Medium", "Low"), start=1)
    }
    db.add_all([vehicle, medium, category, *levels.values()])
    db.commit()
    sign_in(client, "office@sprpta.test")
    numbers = count(1)

    def add(severity="Low", outcome=None, days_ago=1, status=ComplaintStatus.FORWARDED) -> Complaint:
        when = datetime.now(LOCAL) - timedelta(days=days_ago)
        rejected = status == ComplaintStatus.REJECTED
        complaint = Complaint(
            status=status, reference_number=f"SPRPTA-TEST-{next(numbers)}", registered_at=when, vehicle_id=vehicle.id, area_id=galle.id, assigned_l2_user_id=officer.id,
            medium_id=medium.id, category_id=category.id, severity_id=levels[severity].id,
            rejection_type="spam" if rejected else None, rejection_reason="Spam" if rejected else None,
        )
        db.add(complaint)
        db.flush()
        if outcome:
            db.add(
                CaseDecision(
                    complaint_id=complaint.id, decided_by_user_id=officer.id, action=list(DecisionAction)[0],
                    reasoning="Secret reasoning", outcome=outcome,
                )
            )
        db.commit()
        return complaint

    return add


def history(client, **params) -> dict:
    response = client.get(URL, params={"number": "spnb2345", **params})
    assert response.status_code == 200, response.text
    return response.json()


def test_counts_statuses_as_level_one_sees_them_and_keeps_reasoning_private(client, bus):
    bus(outcome=DecisionOutcome.SUBSTANTIATED, status=ComplaintStatus.CLOSED)
    bus(status=ComplaintStatus.UNDER_REVIEW)
    bus(status=ComplaintStatus.REJECTED)

    result = history(client)

    assert result["total"] == 3 and result["confirmed"] == 1 and result["unconfirmed"] == 1
    assert result["by_status"] == [{"status": "forwarded", "count": 2}, {"status": "rejected", "count": 1}]
    assert result["top_category"] == "Overcharging" and result["repeated_categories"] == ["Overcharging"]
    assert "Secret reasoning" not in str(result)


def test_period_limits_the_counts_and_the_current_complaint_is_left_out(client, bus):
    recent = bus(days_ago=2)
    bus(days_ago=200)

    assert history(client, period="30d")["total"] == 1
    assert history(client, period="all")["total"] == 2
    assert history(client, period="30d", exclude_id=recent.id)["total"] == 0


def test_one_confirmed_critical_case_is_high_risk(client, bus):
    bus("Critical", DecisionOutcome.PARTLY_SUBSTANTIATED)
    assert history(client)["risk"] == "High"


def test_points_from_confirmed_cases_decide_the_level(client, bus):
    bus("Medium", DecisionOutcome.SUBSTANTIATED)
    assert history(client)["risk"] == "Moderate"
    bus("High", DecisionOutcome.SUBSTANTIATED)
    bus("Low", DecisionOutcome.SUBSTANTIATED)
    assert history(client)["risk"] == "High"


def test_unconfirmed_complaints_can_only_reach_moderate(client, bus):
    for _ in range(20):
        bus("Critical")
    bus("Critical", DecisionOutcome.NOT_SUBSTANTIATED)
    assert history(client)["risk"] == "Moderate"


def test_old_violations_do_not_count_towards_risk(client, bus):
    bus("Critical", DecisionOutcome.SUBSTANTIATED, days_ago=400)
    assert history(client)["risk"] == "Low"


def test_unknown_bus_is_not_found(client, bus):
    assert client.get(URL, params={"number": "XX-0000"}).status_code == 404
