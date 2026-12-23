from datetime import datetime

from app.core.enums import ComplaintStatus, DecisionAction, DecisionOutcome
from app.core.roles import UserRole
from app.core.timezone import LOCAL
from app.models import CaseDecision, Complaint
from tests.conftest import make_user, sign_in
from tests.test_l1_complaints import URL, form, lists, new_draft  # noqa: F401  (the shared form fixture)


def details(client, complaint_id) -> dict:
    response = client.get(f"{URL}/{complaint_id}/details")
    assert response.status_code == 200, response.text
    return response.json()


def statuses(view) -> list[str]:
    return [step["status"] for step in view["timeline"]]


def test_shows_the_entry_and_the_statuses_with_dates(client, lists):  # noqa: F811
    saved = new_draft(client, lists, reported={"fare": "50"})
    client.post(f"{URL}/{saved['id']}/incomplete")
    client.post(f"{URL}/{saved['id']}/forward")

    view = details(client, saved["id"])

    assert view["status"] == "Forwarded" and view["editable"] is False
    assert statuses(view) == ["Draft", "Incomplete", "Forwarded"]
    assert all(step["at"] for step in view["timeline"])
    shown = {d["label"]: d["value"] for d in view["details"]}
    assert shown["Bus number"] == "sp nb-2345" and shown["Fare (reported)"] == "Rs. 50.00"


def test_nothing_from_the_review_is_shown(client, db, lists):  # noqa: F811
    saved = new_draft(client, lists)
    client.post(f"{URL}/{saved['id']}/forward")
    complaint = db.get(Complaint, saved["id"])
    now = datetime.now(LOCAL)
    complaint.status = ComplaintStatus.CLOSED
    complaint.review_started_at = complaint.decided_at = complaint.closed_at = now
    db.add(
        CaseDecision(
            complaint_id=complaint.id, decided_by_user_id=lists.officer.id, action=list(DecisionAction)[0],
            reasoning="Secret reasoning", outcome=DecisionOutcome.SUBSTANTIATED,
        )
    )
    db.commit()

    view = details(client, saved["id"])

    assert statuses(view) == ["Draft", "Forwarded", "Under review", "Closed"]
    for hidden in ("Secret reasoning", "substantiated", "outcome", "reasoning"):
        assert hidden not in str(view)


def test_only_level_one(client, db, lists):  # noqa: F811
    saved = new_draft(client, lists)
    client.post("/api/auth/logout")
    make_user(db, "chair@sprpta.test", UserRole.L3)
    sign_in(client, "chair@sprpta.test")
    assert client.get(f"{URL}/{saved['id']}/details").status_code == 403
