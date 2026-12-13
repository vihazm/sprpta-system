"""Possible duplicates: the same incident again is flagged, another complaint about the same bus is not."""

from datetime import date, time, timedelta

import pytest
from sqlalchemy import select

from app.core.enums import ComplaintStatus, DuplicateLinkType
from app.models import AuditLog, Complaint, ComplaintCategory, SystemSetting
from app.services import ai_adapter, duplicate_detection_service as dup
from tests.test_l1_complaints import URL, TODAY, form, lists, new_draft  # noqa: F401  (lists is a fixture)

EN_A = "The conductor charged Rs. 400 for a Rs. 250 ticket and refused to give a receipt."
EN_B = "Conductor took 400 rupees although the fare is 250 and gave no ticket."
EN_OTHER = "The bus driver was driving very fast and overtook on a blind curve."
SI_A = "කොන්දොස්තර ටිකට් පතට රු. 250 වෙනුවට රු. 400 අය කළා, රිසිට් පතක් දුන්නේ නැහැ."
SI_B = "කොන්දොස්තර රු. 250 ක ටිකට් එකට රු. 400 ක් ගත්තා, ටිකට් එක දුන්නේ නැහැ."
TA_A = "நடத்துனர் 250 ரூபாய் பயணச்சீட்டுக்கு 400 ரூபாய் வசூலித்தார், ரசீது தரவில்லை."
TA_B = "நடத்துனர் 250 ரூபாய் கட்டணத்துக்கு 400 ரூபாய் வாங்கினார், சீட்டு தரவில்லை."


@pytest.fixture(autouse=True)
def no_model(monkeypatch):
    """The model service is not available in the tests: the lexical measure runs (and says so)."""
    def down(*a, **k):
        raise ai_adapter.AiUnavailable("off")
    monkeypatch.setattr(ai_adapter, "embed", down)


def other_category(db):
    c = ComplaintCategory(name="Dangerous Driving")
    db.add(c)
    db.commit()
    return c.id


def registered(db, lists, number, text, day, *, category=None, at=None, place=None, subject=None):
    c = Complaint(
        vehicle_id=lists.vehicle.id, vehicle_number_entered=lists.vehicle.vehicle_number, area_id=lists.area.id,
        subject=subject or text[:60], description=text, complaint_date=day, incident_time=at, incident_location=place,
        category_id=category, status=ComplaintStatus.FORWARDED, reference_number=f"SPRPTA-2026-{number:06d}",
        medium_id=lists.medium.id, severity_id=lists.severity.id, is_anonymous=True,
        assigned_l2_user_id=lists.officer.id,
    )
    c.category_id = category or lists.category.id
    db.add(c)
    db.commit()
    return c


def new(db, lists, text, day, **kw):
    c = Complaint(
        vehicle_id=lists.vehicle.id, vehicle_number_entered=lists.vehicle.vehicle_number, area_id=lists.area.id,
        subject=text[:60], description=text, complaint_date=day, status=ComplaintStatus.DRAFT, medium_id=lists.medium.id,
        is_anonymous=True, **kw,
    )
    db.add(c)
    db.commit()
    return c


DAY = date.today() - timedelta(days=2)


@pytest.mark.parametrize("a,b", [(EN_A, EN_B), (SI_A, SI_B), (TA_A, TA_B)])
def test_the_same_incident_in_english_sinhala_and_tamil_is_flagged(db, lists, a, b):
    first = registered(db, lists, 1, a, DAY, category=lists.category.id, at=time(8, 30))
    mine = new(db, lists, b, DAY, category_id=lists.category.id, incident_time=time(8, 40))
    found = dup.candidates_for(db, mine)
    assert [c.id for c in found] == [first.id] and found[0].must_decide and found[0].match >= 60
    assert found[0].method == "lexical" and "same day" in found[0].reasons and found[0].category == "Overcharging"


def test_another_complaint_about_the_same_bus_on_another_day_is_not_a_duplicate(db, lists):
    registered(db, lists, 1, EN_OTHER, DAY - timedelta(days=15), category=other_category(db))
    mine = new(db, lists, EN_A, DAY, category_id=lists.category.id)
    assert dup.candidates_for(db, mine) == []


def test_a_different_matter_on_the_same_day_does_not_have_to_be_decided(db, lists):
    registered(db, lists, 1, EN_OTHER, DAY, category=other_category(db))
    mine = new(db, lists, EN_A, DAY, category_id=lists.category.id)
    assert not any(c.must_decide for c in dup.candidates_for(db, mine))


def test_the_thresholds_are_settings(db, lists):
    registered(db, lists, 1, EN_A, DAY, category=lists.category.id)
    mine = new(db, lists, EN_B, DAY, category_id=lists.category.id)
    before = dup.candidates_for(db, mine)[0]
    assert before.method == "lexical" and 35 <= before.match < 60 and not before.must_decide  # a reworded report is shown, not forced
    db.add(SystemSetting(key=dup.SETTING_KEY, value={"must_decide_from": 40}))
    db.commit()
    assert dup.candidates_for(db, mine)[0].must_decide  # the limit is a setting
    db.get(SystemSetting, dup.SETTING_KEY).value = {"show_from": 99, "must_decide_from": 99}
    db.commit()
    assert dup.candidates_for(db, mine) == []  # nothing reaches a limit that high


def test_the_meaning_of_the_text_is_used_when_the_model_is_reachable(db, lists, monkeypatch):
    registered(db, lists, 1, "Overcharged on the ticket", DAY)
    mine = new(db, lists, "Asked for more money than the fare", DAY)
    vectors = {"Overcharged": [1.0, 0.0], "Asked": [0.98, 0.1]}
    monkeypatch.setattr(ai_adapter, "embed", lambda texts, deadline=None: [next(v for k, v in vectors.items() if t.startswith(k)) for t in texts])
    found = dup.candidates_for(db, mine)
    assert found and found[0].method == "semantic" and found[0].description_match >= 90


def test_a_decision_is_recorded_in_the_audit_history_and_nothing_is_rejected(client, db, lists):
    first = registered(db, lists, 1, EN_A, DAY, category=lists.category.id)
    draft = new_draft(client, lists, complaint_date=DAY.isoformat(), description=EN_B, subject="Overcharged on ticket")
    r = client.put(f"{URL}/{draft['id']}/duplicates/{first.id}", json={"link_type": "related"})
    assert r.status_code == 200 and r.json()[0]["link_type"] == "related"
    audit = db.scalars(select(AuditLog).where(AuditLog.action == "duplicate.decide")).one()
    assert audit.details == {"candidate_complaint_id": first.id, "link_type": DuplicateLinkType.RELATED.value}
    assert db.get(Complaint, first.id).status == ComplaintStatus.FORWARDED and db.get(Complaint, draft["id"]).status == ComplaintStatus.DRAFT


def test_the_api_returns_the_card_details(client, db, lists):
    registered(db, lists, 1, EN_A, DAY, category=lists.category.id)
    draft = new_draft(client, lists, complaint_date=DAY.isoformat(), description=EN_B, subject=EN_B[:50], category_id=lists.category.id)
    card = client.get(f"{URL}/{draft['id']}/duplicates").json()[0]
    assert {"reference_number", "incident_date", "category", "description_match", "status", "reasons", "method"} <= card.keys()
    assert card["incident_date"] == DAY.isoformat() and card["category"] == "Overcharging"
