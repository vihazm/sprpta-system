"""Suggested priority and category: configurable rules, never final, never a disciplinary step."""

import pytest

from app.models import ComplaintCategory, Severity, SystemSetting
from app.services import complaint_classification_service as cls, intake_service
from tests.conftest import make_user, sign_in
from app.core.roles import UserRole


@pytest.fixture
def levels(db):
    db.add_all([Severity(name=n, rank=r, forward_days=r, decide_days=r * 2, close_days=r * 3, rating_weight=5 - r) for n, r in (("Critical", 1), ("High", 2), ("Medium", 3), ("Low", 4))])
    db.add_all([ComplaintCategory(name=n) for n in ("Reckless driving", "Overcharging", "Timetable or route", "Staff behaviour")])
    db.commit()


CASES = [
    ("A passenger was injured when the bus had an accident near the junction.", "Critical", True),
    ("The driver was very fast and overtook on a blind curve.", "High", False),
    ("The conductor threatened and abused a woman passenger.", "High", False),
    ("The conductor charged Rs. 400 for a Rs. 250 ticket and gave no receipt.", "Medium", False),
    ("The bus was 40 minutes late and skipped two stops.", "Low", False),
    ("බස් රථයේ අනතුරක් සිදු වූ අතර මගියෙකුට තුවාල විය.", "Critical", True),
    ("நடத்துனர் பயணச்சீட்டுக்கு அதிக கட்டணம் வசூலித்தார்.", "Medium", False),
]


@pytest.mark.parametrize("text,priority,safety", CASES)
def test_representative_complaints_get_the_expected_suggestion(db, levels, text, priority, safety):
    got = cls.suggest_priority(db, text)
    assert got and got["priority"] == priority and got["safety_warning"] is safety
    assert got["status"] == "suggested" and got["basis"] and priority in got["explanation"]


def test_nothing_is_suggested_without_a_matching_rule(db, levels):
    assert cls.suggest_priority(db, "Thank you for the service, all was well.") is None


def test_the_category_name_can_decide_when_the_words_do_not(db, levels):
    assert cls.suggest_priority(db, "See attached.", "Timetable or route")["priority"] == "Low"


def test_the_rules_are_a_setting_not_code(db, levels):
    db.add(SystemSetting(key=cls.SETTING_KEY, value=[{"priority": "High", "why": "local rule", "keywords": ["receipt"], "categories": []}]))
    db.commit()
    got = cls.suggest_priority(db, "No receipt was given")
    assert got["priority"] == "High" and "local rule" in got["explanation"]


def test_the_reading_carries_priority_category_and_why(db, levels):
    data = intake_service.run_pipeline(db, "On 2026-01-10 bus ND-7782 driver was very fast and overtook on a blind curve. 0712345678").data
    assert data["category_name"] == "Reckless driving" and data["severity_suggestion"] == "High"
    assert data["severity_id"] and "overtook" in data["priority_explanation"] and "mentions" in data["category_explanation"]
    assert data["safety_warning"] is False


def test_a_critical_reading_raises_the_safety_flag(db, levels):
    data = intake_service.run_pipeline(db, "Bus ND-7782 had an accident on 2026-01-10 and a passenger was injured. 0712345678").data
    assert data["severity_suggestion"] == "Critical" and data["safety_warning"] is True


def test_the_officer_can_change_the_priority_and_it_is_recorded(client, db, levels):
    make_user(db, "office@sprpta.test", UserRole.L1)
    sign_in(client, "office@sprpta.test")
    made = client.post("/api/l1/intake/text", json={"text": "Bus ND-7782 was late on 2026-01-10. 0712345678"}).json()
    high = db.query(Severity).filter_by(name="High").one().id
    r = client.post(f"/api/l1/intake/{made['intake_id']}/feedback", json={"corrections": [{"field": "severity_id", "value": str(high)}]})
    assert r.status_code == 200 and r.json()["corrections"]["severity_id"]["value"] == str(high)
    bad = client.post(f"/api/l1/intake/{made['intake_id']}/feedback", json={"corrections": [{"field": "severity_id", "value": "9999"}]})
    assert bad.status_code == 422
