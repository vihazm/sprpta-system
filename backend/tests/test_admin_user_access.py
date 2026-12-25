"""Staff accounts: the audit trail and history, password reset and the emailed set-password link."""

import re

import pytest
from sqlalchemy import select

from app.core.roles import UserRole
from app.models import AuditLog
from app.services import messaging_service
from tests.conftest import PASSWORD, make_user, sign_in

USERS = "/api/admin/users"
NEW_PASSWORD = "another-password-2"


@pytest.fixture
def admin(db, client):
    make_user(db, "boss@sprpta.test", UserRole.ADMIN, full_name="Boss Admin")
    assert sign_in(client, "boss@sprpta.test").status_code == 200
    return client


@pytest.fixture
def links(monkeypatch):
    sent: list[str] = []

    def keep(recipient, link, hours):
        sent.append(link)

    monkeypatch.setattr(messaging_service, "send_password_link", keep)
    return sent


def body(user, **changes):
    return {"full_name": user.full_name, "login": user.login, "role": user.role.value, "area_id": None,
            "is_active": True, **changes}


def actions(db):
    return list(db.scalars(select(AuditLog.action).where(AuditLog.entity_type == "users").order_by(AuditLog.id)))


def test_every_change_to_an_account_is_audited_and_listed(db, admin):
    created = admin.post(USERS, json={"full_name": "New Person", "login": "new@sprpta.test", "role": "l1",
                                      "password": PASSWORD}).json()
    user_url = f"{USERS}/{created['id']}"
    change = {"full_name": "Renamed", "login": "new@sprpta.test", "role": "l1", "area_id": None, "is_active": False}
    assert admin.put(user_url, json=change).status_code == 200
    assert admin.put(user_url, json=change).status_code == 200  # saving nothing new records nothing
    assert admin.post(f"{user_url}/unlock").status_code == 200

    assert actions(db) == ["user.create", "user.update", "user.deactivate", "user.unlock"]
    history = admin.get(f"{user_url}/history").json()
    assert [h["action"] for h in history] == ["unlock", "deactivate", "update", "create"]
    assert history[2]["changed"] == ["full_name"] and history[2]["actor_name"] == "Boss Admin"


def test_reset_password_signs_the_person_out_and_never_records_the_password(db, admin, client):
    user = make_user(db, "officer@sprpta.test", UserRole.L1)
    theirs = type(client)(client.app)
    assert sign_in(theirs, user.login).status_code == 200

    assert admin.post(f"{USERS}/{user.id}/password", json={"password": "short"}).status_code == 422
    assert admin.post(f"{USERS}/{user.id}/password", json={"password": NEW_PASSWORD}).status_code == 200

    assert theirs.get("/api/auth/me").status_code == 401
    assert sign_in(theirs, user.login).status_code == 401
    assert sign_in(theirs, user.login, NEW_PASSWORD).status_code == 200
    assert admin.get("/api/auth/me").status_code == 200  # the administrator stays signed in
    row = db.scalar(select(AuditLog).where(AuditLog.action == "user.password_reset"))
    assert row.details is None


def test_the_emailed_link_sets_a_password_once(db, admin, client, links):
    user = make_user(db, "officer@sprpta.test", UserRole.L1)
    assert admin.post(f"{USERS}/{user.id}/password-link").status_code == 204
    token = re.search(r"/set-password#token=(\S+)", links[0]).group(1)
    visitor = type(client)(client.app)

    assert visitor.post("/api/auth/set-password", json={"token": "nonsense", "password": NEW_PASSWORD}).status_code == 400
    assert visitor.post("/api/auth/set-password", json={"token": token, "password": NEW_PASSWORD}).status_code == 204
    assert visitor.post("/api/auth/set-password", json={"token": token, "password": PASSWORD}).status_code == 400
    assert sign_in(visitor, user.login, NEW_PASSWORD).status_code == 200
    assert actions(db) == ["user.password_link_sent", "user.password_set"]


def test_a_link_token_is_not_a_session_and_needs_an_email(db, admin, client, links):
    user = make_user(db, "officer@sprpta.test", UserRole.L1)
    admin.post(f"{USERS}/{user.id}/password-link")
    visitor = type(client)(client.app)
    visitor.cookies.set("sprpta_at", links[0].split("#token=")[1])
    assert visitor.get("/api/auth/me").status_code == 401

    phone = make_user(db, "+94771234567", UserRole.L1)
    assert admin.post(f"{USERS}/{phone.id}/password-link").json()["detail"]["code"] == "no_email"


def test_only_the_admin_may_use_these(db, client):
    user = make_user(db, "office@sprpta.test", UserRole.L1)
    sign_in(client, user.login)
    assert client.post(f"{USERS}/{user.id}/password", json={"password": NEW_PASSWORD}).status_code == 403
    assert client.post(f"{USERS}/{user.id}/password-link").status_code == 403
    assert client.get(f"{USERS}/{user.id}/history").status_code == 403
