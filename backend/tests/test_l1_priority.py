import pytest

from app.core.roles import UserRole
from app.models import ComplaintCategory, Severity, SystemSetting
from tests.conftest import make_user, sign_in

URL = "/api/l1/complaints/priority-suggestion"


@pytest.fixture
def levels(db, client) -> dict:
    make_user(db, "office@sprpta.test", UserRole.L1)
    for rank, name in enumerate(("Critical", "High", "Medium", "Low"), start=1):
        db.add(Severity(name=name, rank=rank, forward_days=1, decide_days=3, close_days=7, rating_weight=1))
    category = ComplaintCategory(name="Overcharging")
    db.add(category)
    db.commit()
    sign_in(client, "office@sprpta.test")
    return {"category": category.id}


def suggest(client, **body):
    response = client.post(URL, json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_the_most_severe_match_wins(client, levels):
    result = suggest(client, subject="Late bus", description="The driver was drunk and there was an accident.")
    assert result["severity"] == "Critical" and result["urgent"] is True
    assert "accident" in result["reason"]


def test_english_words_are_matched_whole(client, levels):
    assert suggest(client, description="I wrote down the number plate.") is None
    assert suggest(client, description="The bus was late.")["severity"] == "Low"


def test_category_suggests_a_level_and_nothing_matching_suggests_nothing(client, levels):
    result = suggest(client, category_id=levels["category"])
    assert result["severity"] == "Medium" and result["urgent"] is False
    assert suggest(client, subject="Hello") is None


def test_sinhala_words_are_recognised(client, levels):
    assert suggest(client, description="බසය අනතුරකට ලක්විය")["severity"] == "Critical"


def test_saved_rules_replace_the_built_in_ones(client, db, levels):
    db.add(SystemSetting(key="priority_rules", value={"High": {"keywords": ["umbrella"], "categories": []}}))
    db.commit()
    assert suggest(client, description="Left my umbrella")["severity"] == "High"
    assert suggest(client, description="There was an accident") is None
