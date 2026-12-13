"""Deadline alerts: derived from the complaints, never duplicated, read markers per user, deadlines are a setting."""

from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from app.core.enums import ComplaintStatus as S
from app.core.timezone import LOCAL
from app.models import Complaint, NotificationRead, SystemSetting
from app.services import l1_notification_service as svc
from tests.test_l1_complaints import URL, lists, new_draft  # noqa: F401  (lists is a fixture)

N = "/api/l1/notifications"


def P(lists):  # the officer, as the service sees them
    return SimpleNamespace(id=lists.l1.id)


def aged(db, c, **fields):
    for k, v in fields.items():
        setattr(c, k, v)
    db.commit()


def hours_ago(h):
    return datetime.now(LOCAL) - timedelta(hours=h)


def portal(db, lists, hours, n=1):
    c = Complaint(status=S.SUBMITTED, subject=f"portal{n}", description="d", created_at=hours_ago(hours), submitted_via_portal=True)
    db.add(c)
    db.commit()
    return c


def test_portal_submissions_are_soon_then_overdue_by_the_configured_hours(db, lists):
    fresh, soon, late = portal(db, lists, 2, 1), portal(db, lists, 20, 2), portal(db, lists, 30, 3)
    got = {a.complaint_id: a.level for a in svc.alerts(db, P(lists))}
    assert got == {soon.id: "soon", late.id: "overdue"} and fresh.id not in got
    db.add(SystemSetting(key=svc.SETTING_KEY, value={"portal_due_hours": 48, "portal_soon_hours": 40}))
    db.commit()
    assert svc.alerts(db, P(lists)) == []


def test_overdue_comes_first_and_keys_are_stable_so_nothing_is_notified_twice(db, lists):
    portal(db, lists, 20, 1)
    late = portal(db, lists, 30, 2)
    first = svc.alerts(db, P(lists))
    assert first[0].complaint_id == late.id and [a.key for a in first] == [a.key for a in svc.alerts(db, P(lists))]
    assert len({a.key for a in first}) == len(first)


def test_stale_drafts_and_incomplete_cases_alert_and_recent_ones_do_not(db, lists, client):
    old, recent = new_draft(client, lists), new_draft(client, lists, subject="Recent")
    aged(db, db.get(Complaint, old["id"]), created_at=datetime.now(LOCAL) - timedelta(days=5))
    kinds = {a.kind for a in svc.alerts(db, P(lists)) if a.complaint_id in (old["id"], recent["id"])}
    assert kinds == {"draft_stale"} and all(a.complaint_id != recent["id"] for a in svc.alerts(db, P(lists)))
    c = db.get(Complaint, old["id"])
    aged(db, c, status=S.INCOMPLETE, reference_number="SPRPTA-2026-000777", paused_since=datetime.now(LOCAL) - timedelta(days=9))
    assert [a.kind for a in svc.alerts(db, P(lists)) if a.complaint_id == old["id"]] == ["incomplete_stale"]


def test_the_list_marks_read_per_user_without_duplicates(client, db, lists):
    c = portal(db, lists, 30)
    body = client.get(N).json()
    assert body["unread"] == 1 and body["items"][0]["read"] is False
    key = body["items"][0]["key"]
    for _ in range(2):  # repeating is harmless
        done = client.post(f"{N}/read", json={"keys": [key]}).json()
        assert done["unread"] == 0 and done["items"][0]["read"] is True
    assert db.query(NotificationRead).count() == 1
    assert client.post(f"{N}/read", json={"keys": ["bad key"]}).status_code == 422
    assert client.post(f"{N}/read", json={"keys": ["portal_overdue:999999"]}).json()["unread"] == 0  # unknown keys are ignored
    assert db.query(NotificationRead).count() == 1


def test_read_all_and_a_new_alert_is_unread_again(client, db, lists):
    portal(db, lists, 30, 1)
    assert client.post(f"{N}/read-all").json()["unread"] == 0
    portal(db, lists, 31, 2)
    assert client.get(N).json()["unread"] == 1


def test_only_level_one_can_read_alerts(client, db, lists):
    client.post("/api/auth/logout")
    assert client.get(N).status_code == 401
    assert client.post(f"{N}/read-all").status_code in (401, 403)


def test_a_case_you_forwarded_alerts_when_it_passes_its_target_and_other_officers_cases_do_not(client, db, lists):
    mine = new_draft(client, lists)
    assert client.post(f"/api/l1/complaints/{mine['id']}/forward").status_code == 200
    c = db.get(Complaint, mine["id"])
    assert [a for a in svc.alerts(db, P(lists)) if a.kind == "forwarded_overdue"] == []  # still inside its target
    aged(db, c, registered_at=datetime.now(LOCAL) - timedelta(days=90), forwarded_at=datetime.now(LOCAL) - timedelta(days=90))
    assert [a.complaint_id for a in svc.alerts(db, P(lists)) if a.kind == "forwarded_overdue"] == [c.id]
    assert svc.alerts(db, SimpleNamespace(id=lists.l1.id + 1000)) == []  # not entered by that officer


def test_only_the_most_urgent_are_listed_but_unread_counts_all(client, db, lists):
    for n in range(svc.SHOWN + 5):
        portal(db, lists, 30 + n, n)
    body = client.get(N).json()
    assert len(body["items"]) == svc.SHOWN and body["unread"] == body["total"] == svc.SHOWN + 5
