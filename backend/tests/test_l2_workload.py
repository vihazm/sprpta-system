"""The Level 2 workload and deadline board (/api/l2/workload) and the "due soon" flag on the case rows."""

from datetime import datetime, timedelta

from sqlalchemy import select

from app.core.enums import ComplaintStatus
from app.core.l2_limits import DUE_SOON_DAYS
from app.core.timezone import LOCAL
from app.models import ImplementationRecord, SolutionDocument
from tests.conftest import sign_in
from tests.test_is_cases import staff, to_implementation  # noqa: F401  (staff is a fixture)
from tests.test_l2_cases import URL, area, forwarded  # noqa: F401  (area is a fixture)

WORKLOAD = "/api/l2/workload"
LOW_DECIDE_DAYS = 14  # the Low severity of the shared test setup


def due_in(db, s, days: int, **changes):
    """A Low case still to decide whose decide-by target falls exactly `days` days from now."""
    return forwarded(db, s, age=timedelta(days=LOW_DECIDE_DAYS - days), **changes)


def ids(section) -> dict[str, list[int]]:
    return {g["key"]: [r["id"] for r in g["items"]] for g in section["groups"]}


def test_only_area_officers_may_open_the_workload_board(client, db, area):
    client.post("/api/auth/logout")
    assert client.get(WORKLOAD).status_code == 401
    sign_in(client, "office@sprpta.test")
    assert client.get(WORKLOAD).status_code == 403


def test_the_board_shows_only_the_officers_own_area(client, db, area):
    mine = due_in(db, area, 5)
    due_in(db, area, 5, area=area.matara, vehicle=area.other_bus)
    board = client.get(WORKLOAD).json()
    assert ids(board["decide"]) == {"week": [mine.id]}
    assert board["decide"]["count"] == 1


def test_a_case_due_in_exactly_the_due_soon_days_is_due_soon_and_one_day_later_is_not(client, db, area):
    soon = due_in(db, area, DUE_SOON_DAYS)
    later = due_in(db, area, DUE_SOON_DAYS + 1)
    board = client.get(WORKLOAD).json()
    assert board["due_soon_days"] == DUE_SOON_DAYS
    assert board["due_soon"] == 1
    assert ids(board["decide"]) == {"soon": [soon.id], "week": [later.id]}
    rows = {r["id"]: r for r in client.get(URL).json()["items"]}  # the Cases page flags the same cases
    assert rows[soon.id]["due_soon"] is True and rows[later.id]["due_soon"] is False
    assert [r["days_left"] for g in board["decide"]["groups"] for r in g["items"]] == [DUE_SOON_DAYS, DUE_SOON_DAYS + 1]


def test_cases_are_grouped_by_the_days_left(client, db, area):
    overdue = due_in(db, area, -1)
    # Due in two minutes: still today, unless the test runs in the last two minutes of the day.
    today = forwarded(db, area, age=timedelta(days=LOW_DECIDE_DAYS) - timedelta(minutes=2))
    today_key = "today" if (datetime.now(LOCAL) + timedelta(minutes=2)).date() == datetime.now(LOCAL).date() else "soon"
    soon = due_in(db, area, 2)
    week = due_in(db, area, 7)
    later = due_in(db, area, 8)
    board = client.get(WORKLOAD).json()
    expected = {"overdue": [overdue.id], "soon": [soon.id], "week": [week.id], "later": [later.id]}
    expected[today_key] = sorted([today.id, *expected.get(today_key, [])])
    assert {k: sorted(v) for k, v in ids(board["decide"]).items()} == expected
    assert board["overdue"] == 1
    assert board["due_soon"] == 2  # today and 2 days; an overdue case is not "due soon"
    assert [r["overdue"] for r in board["decide"]["groups"][0]["items"]] == [True]


def test_time_spent_incomplete_moves_the_due_date(client, db, area):
    paused = due_in(db, area, 1, paused_total=timedelta(days=4))  # would be due tomorrow, now 4 days later
    board = client.get(WORKLOAD).json()
    assert ids(board["decide"]) == {"week": [paused.id]}  # 5 days left, not the 1 it would be without the pause
    assert board["due_soon"] == 0


def test_the_board_lists_the_cases_with_the_ground_staff_and_those_waiting_for_approval(client, db, staff):
    first = to_implementation(client, db, staff)
    second = to_implementation(client, db, staff)
    done_late = to_implementation(client, db, staff)
    done_early = to_implementation(client, db, staff)
    for case, hours_ago in ((done_late, 1), (done_early, 30)):
        document = db.scalar(select(SolutionDocument.id).where(SolutionDocument.complaint_id == case.id))
        db.add(
            ImplementationRecord(
                complaint_id=case.id,
                solution_document_id=document,
                done_by_user_id=staff.officer.id,
                done_note="Carried out.",
                done_at=datetime.now(LOCAL) - timedelta(hours=hours_ago),
            )
        )
        case.status = ComplaintStatus.DONE_AWAITING_APPROVAL
    db.commit()

    board = client.get(WORKLOAD).json()
    assert board["with_ground_staff"] == 2 and board["waiting_for_approval"] == 2
    assert sorted(i for ids_ in ids(board["implement"]).values() for i in ids_) == sorted([first.id, second.id])
    assert [r["id"] for r in board["approve"]] == [done_early.id, done_late.id]  # oldest first
    assert board["decide"]["count"] == 0  # a case past its decision is not a decision any more
    assert board["decide"]["groups"] == []


def test_escalated_and_closed_cases_are_not_on_the_board(client, db, area):
    shown = due_in(db, area, 5)
    due_in(db, area, 5, status=ComplaintStatus.ESCALATED, escalated_at=datetime.now(LOCAL))
    due_in(db, area, 5, status=ComplaintStatus.CLOSED, closed_at=datetime.now(LOCAL))
    due_in(db, area, 5, status=ComplaintStatus.AWAITING_IMPLEMENTATION, escalated_at=datetime.now(LOCAL))  # Level 3's
    board = client.get(WORKLOAD).json()
    assert ids(board["decide"]) == {"week": [shown.id]}
    assert board["implement"]["count"] == 0 and board["with_ground_staff"] == 0 and board["waiting_for_approval"] == 0


def test_the_board_can_be_filtered_by_severity(client, db, area):
    critical = forwarded(db, area, severity=area.critical, age=timedelta(hours=2))
    due_in(db, area, 5)
    board = client.get(WORKLOAD, params={"severity": "critical"}).json()
    assert [i for found in ids(board["decide"]).values() for i in found] == [critical.id]  # due within a day
    assert board["due_soon"] == 1
    assert client.get(WORKLOAD, params={"severity": "bogus"}).status_code == 422


def test_an_empty_board_is_empty(client, db, area):
    board = client.get(WORKLOAD).json()
    assert board["overdue"] == 0 and board["due_soon"] == 0 and board["approve"] == []
    assert board["decide"] == {"count": 0, "groups": []}
