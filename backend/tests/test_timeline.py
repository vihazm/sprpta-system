"""The tracking timeline shows only stages that really happened, with their recorded times."""

from tests.test_l1_complaints import URL, lists, new_draft  # noqa: F401  (lists is a fixture)


def stages(body):
    return {s["key"]: s for s in body["stages"]}


def test_a_draft_has_only_the_received_stage_done(client, db, lists):
    draft = new_draft(client, lists)
    body = client.get(f"{URL}/{draft['id']}/timeline").json()
    s = stages(body)
    assert body["status"] == "draft" and s["received"]["state"] == "done" and s["received"]["at"]
    assert s["registered"]["state"] == "current" and s["registered"]["at"] is None
    assert s["forwarded"]["at"] is None and s["closed"]["at"] is None  # nothing is dated before it happens


def test_forwarding_adds_real_times_and_a_plain_event(client, db, lists):
    draft = new_draft(client, lists)
    assert client.post(f"{URL}/{draft['id']}/forward").status_code == 200
    body = client.get(f"{URL}/{draft['id']}/timeline").json()
    s = stages(body)
    assert body["reference"] and s["registered"]["state"] == "done" and s["forwarded"]["state"] == "done" and s["forwarded"]["at"]
    assert s["review"]["state"] == "waiting" and s["review"]["at"] is None and s["escalated"]["state"] == "skipped"
    assert "Registered and forwarded to the Level 2 officer" in [e["text"] for e in body["events"]]
    assert all(e["actor"] for e in body["events"])


def test_a_rejected_complaint_ends_at_rejected_with_its_reason(client, db, lists):
    draft = new_draft(client, lists)
    r = client.post(f"{URL}/{draft['id']}/reject", json={"rejection_type": "invalid", "reason": "Not a bus complaint"})
    assert r.status_code == 200, r.text
    body = client.get(f"{URL}/{draft['id']}/timeline").json()
    keys = [s["key"] for s in body["stages"]]
    assert keys[-1] == "rejected" and "forwarded" not in keys and stages(body)["rejected"]["note"] == "Not a bus complaint"


def test_events_belong_to_this_complaint_only_and_unknown_is_404(client, db, lists):
    a, b = new_draft(client, lists), new_draft(client, lists, subject="Other")
    client.post(f"{URL}/{a['id']}/forward")
    assert not any("forwarded" in e["text"] for e in client.get(f"{URL}/{b['id']}/timeline").json()["events"])
    assert client.get(f"{URL}/999999/timeline").status_code == 404
    client.post("/api/auth/logout")
    assert client.get(f"{URL}/{a['id']}/timeline").status_code == 401
