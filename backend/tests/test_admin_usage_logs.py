"""Usage logs (UC-AD-05): sign-ins, sign-outs and failed sign-ins, filtered, with complainants masked."""

from datetime import datetime, timedelta

from app.core.roles import UserRole
from app.core.timezone import LOCAL
from app.models import UsageLog
from app.services.usage_log_service import masked_ip
from tests.conftest import make_complainant, make_user, sign_in

URL = "/api/admin/usage-logs"


def admin(client, db):
    make_user(db, "admin@sprpta.test", UserRole.ADMIN, full_name="Sarah Admin")
    sign_in(client, "admin@sprpta.test")


def test_only_the_admin_may_open_usage_logs(client, db):
    assert client.get(URL).status_code == 401
    make_user(db, "office@sprpta.test", UserRole.L1)
    sign_in(client, "office@sprpta.test")
    assert client.get(URL).status_code == 403


def test_sign_ins_are_listed_newest_first_with_complainants_masked(client, db):
    make_complainant(db, "client@sprpta.test")
    sign_in(client, "client@sprpta.test")
    client.post("/api/auth/logout")
    admin(client, db)

    page = client.get(URL).json()
    assert [(r["event"], r["role"]) for r in page["items"]] == [
        ("login", "Administrator"), ("logout", "Portal"), ("login", "Portal")
    ]
    assert page["items"][0]["who"] == "Sarah Admin"  # staff are shown by name
    assert page["items"][2]["who"] == "T*** C*****"  # complainants are masked (Test Client)
    assert page["counts"] == {"all": 3, "login": 2, "logout": 1, "login_failed": 0}


def test_a_failed_sign_in_shows_why(client, db):
    make_user(db, "locked@sprpta.test", UserRole.L1, locked_until=datetime.now(LOCAL) + timedelta(minutes=10))
    sign_in(client, "locked@sprpta.test")
    sign_in(client, "nobody@sprpta.test")
    admin(client, db)

    failed = client.get(URL, params={"event": "login_failed"}).json()
    assert failed["total"] == 2
    assert [(r["who"], r["note"]) for r in failed["items"]] == [("Unknown login", None), ("Test l1", "locked")]


def test_filters_by_role_search_and_date(client, db):
    make_user(db, "kamal_office@sprpta.test", UserRole.L1, full_name="Kamal Silva")
    sign_in(client, "kamal_office@sprpta.test")
    admin(client, db)
    old = UsageLog(event_type="login", user_id=None, occurred_at=datetime.now(LOCAL) - timedelta(days=10))
    db.add(old)
    db.commit()

    assert [r["who"] for r in client.get(URL, params={"role": "l1"}).json()["items"]] == ["Kamal Silva"]
    assert [r["who"] for r in client.get(URL, params={"search": "kamal"}).json()["items"]] == ["Kamal Silva"]
    assert client.get(URL, params={"search": "kamal_office"}).json()["total"] == 1  # an underscore is matched as typed
    assert client.get(URL, params={"search": "kamal%"}).json()["total"] == 0

    today = datetime.now(LOCAL).date().isoformat()
    assert client.get(URL, params={"date_from": today, "date_to": today}).json()["total"] == 2
    assert client.get(URL).json()["total"] == 3


def test_the_last_part_of_an_ip_address_is_hidden():
    assert masked_ip("203.94.12.57") == "203.94.12.x"
    assert masked_ip("2001:db8:85a3::8a2e:370:7334") == "2001:db8:85a3:…"
    assert masked_ip(None) is None
