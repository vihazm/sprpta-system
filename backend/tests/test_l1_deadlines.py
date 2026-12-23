from datetime import datetime, timedelta

from app.core.roles import UserRole
from app.core.timezone import LOCAL
from app.models import Complaint
from tests.conftest import make_user, sign_in
from tests.test_l1_complaints import URL, lists, new_draft  # noqa: F401  (the shared form fixture)

DEADLINES = "/api/l1/dashboard/deadlines"


def age(db, complaint_id: int, days: int) -> None:
    row = db.get(Complaint, complaint_id)
    row.created_at = datetime.now(LOCAL) - timedelta(days=days)
    if row.registered_at:
        row.registered_at = row.paused_since = row.created_at
    db.commit()


def test_sorts_open_cases_into_late_due_today_and_waiting(client, db, lists):  # noqa: F811
    late = new_draft(client, lists, subject="Late one")  # High severity: forward within 1 day
    today = new_draft(client, lists, subject="Due today")
    new_draft(client, lists, subject="Fresh one")
    paused = new_draft(client, lists, subject="Waiting for details")
    client.post(f"{URL}/{paused['id']}/incomplete")
    age(db, late["id"], 5)
    age(db, today["id"], 1)
    age(db, paused["id"], 30)

    result = client.get(DEADLINES).json()

    assert (result["late"], result["due_today"], result["waiting"]) == (1, 1, 2)
    assert [c["state"] for c in result["cases"][:2]] == ["late", "due_today"]
    stopped = next(c for c in result["cases"] if c["id"] == paused["id"])
    assert stopped["state"] == "waiting" and stopped["due_date"] is None


def test_the_admins_time_target_decides_and_forwarded_cases_drop_off(client, db, lists):  # noqa: F811
    saved = new_draft(client, lists)
    age(db, saved["id"], 5)
    lists.severity.forward_days = 30
    db.commit()
    assert client.get(DEADLINES).json()["late"] == 0

    client.post(f"{URL}/{saved['id']}/forward")
    assert client.get(DEADLINES).json()["cases"] == []


def test_only_level_one(client, db, lists):  # noqa: F811
    client.post("/api/auth/logout")
    make_user(db, "chair@sprpta.test", UserRole.L3)
    sign_in(client, "chair@sprpta.test")
    assert client.get(DEADLINES).status_code == 403
