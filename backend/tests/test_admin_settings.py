"""Settings (UC-AD-07): time targets and the staff rating constants."""

import pytest
from sqlalchemy import select

from app.core.roles import UserRole
from app.models import AuditLog, Severity, SystemSetting
from tests.conftest import make_user, sign_in

URL = "/api/admin/settings"


@pytest.fixture
def severities(db, client):
    rows = [
        Severity(name="Critical", rank=1, forward_days=0, decide_days=1, close_days=3, rating_weight=8),
        Severity(name="Low", rank=4, forward_days=3, decide_days=14, close_days=30, rating_weight=1),
    ]
    db.add_all(rows)
    db.commit()
    make_user(db, "admin@sprpta.test", UserRole.ADMIN, full_name="Sarah Admin")
    sign_in(client, "admin@sprpta.test")
    return rows


def rating(severities, **changes) -> dict:
    body = {
        "weights": [{"severity_id": s.id, "weight": float(s.rating_weight)} for s in severities],
        "penalty_multiplier": 5,
        "credit_value": 2,
        "credit_cap": 10,
        "window_months": 12,
        "partial_factor": 0.5,
        "band_limits": {"excellent": 90, "good": 75, "needs_improvement": 60},
    }
    return {**body, **changes}


def test_only_the_admin_may_open_settings(client, db):
    assert client.get(URL).status_code == 401
    make_user(db, "office@sprpta.test", UserRole.L1)
    sign_in(client, "office@sprpta.test")
    assert client.get(URL).status_code == 403


def test_settings_show_the_targets_and_the_default_rating_constants(client, severities):
    got = client.get(URL).json()
    assert [t["name"] for t in got["time_targets"]] == ["Critical", "Low"]
    assert got["time_targets"][0] | {"severity_id": 0} == {
        "severity_id": 0, "name": "Critical", "forward_days": 0, "decide_days": 1, "close_days": 3
    }
    assert got["rating"]["weights"][0]["weight"] == 8
    assert got["rating"]["penalty_multiplier"] == 5 and got["rating"]["formula_version"] == 1
    assert got["rating"]["band_limits"] == {"excellent": 90, "good": 75, "needs_improvement": 60}


def test_a_time_target_change_is_saved_and_audited(client, db, severities):
    low = severities[1]
    body = {"targets": [{"severity_id": low.id, "forward_days": 2, "decide_days": 10, "close_days": 30}]}
    saved = client.put(f"{URL}/time-targets", json=body)
    assert saved.status_code == 200
    assert saved.json()["time_targets"][1]["decide_days"] == 10

    db.refresh(low)
    assert (low.forward_days, low.decide_days, low.close_days) == (2, 10, 30)
    audit = db.scalar(select(AuditLog).where(AuditLog.action == "settings.time_targets"))
    assert audit.entity_id == low.id
    assert audit.details["changes"] == {"forward_days": {"from": 3, "to": 2}, "decide_days": {"from": 14, "to": 10}}


@pytest.mark.parametrize(
    ("target", "code"),
    [
        ({"forward_days": 5, "decide_days": 2, "close_days": 30}, "targets_out_of_order"),
        ({"severity_id": 999, "forward_days": 1, "decide_days": 2, "close_days": 3}, "unknown_severity"),
    ],
)
def test_bad_time_targets_are_refused(client, severities, target, code):
    body = {"targets": [{"severity_id": severities[1].id, **target}]}
    refused = client.put(f"{URL}/time-targets", json=body)
    assert refused.status_code == 422 and refused.json()["detail"]["code"] == code


def test_negative_days_are_refused(client, severities):
    body = {"targets": [{"severity_id": severities[0].id, "forward_days": -1, "decide_days": 1, "close_days": 3}]}
    assert client.put(f"{URL}/time-targets", json=body).status_code == 422


def test_a_rating_change_is_saved_raises_the_formula_version_and_is_audited(client, db, severities):
    critical = severities[0]
    body = rating(severities, penalty_multiplier=6, weights=[{"severity_id": critical.id, "weight": 10}])
    saved = client.put(f"{URL}/rating", json=body).json()["rating"]
    assert saved["penalty_multiplier"] == 6 and saved["formula_version"] == 2
    assert saved["weights"][0]["weight"] == 10

    db.refresh(critical)
    assert critical.rating_weight == 10
    assert db.get(SystemSetting, "rating.penalty_multiplier").value == 6
    audit = db.scalar(select(AuditLog).where(AuditLog.action == "settings.rating"))
    assert audit.details["formula_version"] == 2
    assert set(audit.details["changes"]) == {"penalty_multiplier", "weight.Critical"}


def test_saving_the_same_values_changes_nothing(client, db, severities):
    saved = client.put(f"{URL}/rating", json=rating(severities)).json()["rating"]
    assert saved["formula_version"] == 1
    assert db.scalar(select(AuditLog).where(AuditLog.action == "settings.rating")) is None


def test_band_limits_must_go_down(client, severities):
    body = rating(severities, band_limits={"excellent": 70, "good": 75, "needs_improvement": 60})
    refused = client.put(f"{URL}/rating", json=body)
    assert refused.status_code == 422 and refused.json()["detail"]["code"] == "bands_out_of_order"


def test_a_partial_factor_above_one_is_refused(client, severities):
    assert client.put(f"{URL}/rating", json=rating(severities, partial_factor=1.5)).status_code == 422
