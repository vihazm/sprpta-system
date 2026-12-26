"""My Work: a ground staff member's own finished work, sorted, filtered and never anyone else's."""

from datetime import datetime, timedelta

import pymupdf
from sqlalchemy import select

from app.core.timezone import LOCAL
from app.models import AuditLog, ImplementationRecord
from app.schemas.is_cases import WorkRow
from app.services import work_summary_pdf
from tests.test_is_cases import IS, L2, PNG, sign_in_as, staff, to_implementation, uploads  # noqa: F401  (fixtures)
from tests.test_l2_cases import area  # noqa: F401  (fixture)

URL = f"{IS}/handled"


def handled(client, **params):
    r = client.get(URL, params=params)
    assert r.status_code == 200, r.text
    return r.json()


def ids(page):
    return [row["id"] for row in page["items"]]


def done_cases(client, db, s, count, login="ground@sprpta.test", **changes):
    """Cases decided by the officer (signed in) and then marked done by one ground staff member (signed in after)."""
    cases = [to_implementation(client, db, s, **changes) for _ in range(count)]
    sign_in_as(client, login)
    for case in cases:
        assert client.post(f"{IS}/{case.id}/done", json={"note": f"Work on {case.id}."}).status_code == 200
    return cases


def carried_out(db, case, moment):
    record = db.scalar(select(ImplementationRecord).where(ImplementationRecord.complaint_id == case.id))
    record.done_at = moment
    db.commit()


def approve(client, case):
    sign_in_as(client, "gihan@sprpta.test")
    assert client.post(f"{L2}/{case.id}/approve").status_code == 200
    sign_in_as(client, "ground@sprpta.test")


def test_it_lists_only_the_cases_this_person_marked_done(client, db, staff):
    waiting = to_implementation(client, db, staff)  # nobody has carried this one out
    mine = done_cases(client, db, staff, 1)[0]
    sign_in_as(client, "gihan@sprpta.test")
    theirs = done_cases(client, db, staff, 1, login="ground2@sprpta.test")[0]

    page = handled(client)
    assert ids(page) == [theirs.id] and page["overall"]["all"] == 1
    sign_in_as(client, "ground@sprpta.test")
    page = handled(client)
    assert ids(page) == [mine.id] and page["overall"]["all"] == 1 and page["this_month"] == 1
    assert ids(handled(client, search=theirs.reference_number)) == []
    assert waiting.id not in ids(page)


def test_nothing_about_the_complainant_is_in_the_list(client, db, staff):
    done_cases(client, db, staff, 1)
    text = str(handled(client))
    for private in ("Kamala Fernando", "0771234567", "Overtook on a blind bend"):
        assert private not in text


def test_the_filters_and_counts_follow_approval_and_proof(client, db, staff, uploads):
    closed, proven, bare = done_cases(client, db, staff, 3)
    assert client.post(f"{IS}/{proven.id}/proof", files={"file": ("p.png", PNG, "image/png")}).status_code == 201
    approve(client, closed)

    page = handled(client)
    assert page["counts"] == {"all": 3, "waiting": 2, "closed": 1, "no_proof": 1}
    assert set(ids(handled(client, show="waiting"))) == {proven.id, bare.id}
    assert ids(handled(client, show="closed")) == [closed.id]
    assert ids(handled(client, show="no_proof")) == [bare.id]
    rows = {row["id"]: row for row in page["items"]}
    assert rows[proven.id]["proof_files"] == 1 and rows[bare.id]["proof_files"] == 0
    assert rows[closed.id]["approved_on"] is not None and rows[bare.id]["approved_on"] is None
    assert client.get(f"{IS}/{closed.id}").json()["done"]["approved_on"] is not None


def test_it_sorts_by_day_approval_and_case_id(client, db, staff):
    first, second, third = done_cases(client, db, staff, 3)
    now = datetime.now(LOCAL)
    carried_out(db, first, now - timedelta(hours=1))
    carried_out(db, second, now - timedelta(hours=3))
    carried_out(db, third, now - timedelta(hours=2))
    approve(client, second)

    assert ids(handled(client)) == [first.id, third.id, second.id]
    assert ids(handled(client, sort="oldest")) == [second.id, third.id, first.id]
    assert ids(handled(client, sort="approved"))[0] == second.id  # the ones not approved yet come last
    assert ids(handled(client, sort="reference")) == [first.id, second.id, third.id]


def test_periods_use_the_day_it_was_carried_out(client, db, staff):
    recent, last_month, old = done_cases(client, db, staff, 3)
    month = datetime.now(LOCAL).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    carried_out(db, last_month, month - timedelta(minutes=1))
    carried_out(db, old, month - timedelta(days=400))

    page = handled(client, period="month")
    assert ids(page) == [recent.id] and page["counts"]["all"] == 1 and page["overall"]["all"] == 3
    assert ids(handled(client, period="last_month")) == [last_month.id]
    assert old.id not in ids(handled(client, period="year"))
    assert len(ids(handled(client))) == 3


def test_search_and_action_narrow_the_list(client, db, staff):
    one, two = done_cases(client, db, staff, 2)
    assert ids(handled(client, search=one.reference_number.lower())) == [one.id]
    assert ids(handled(client, search=f"work on {two.id}")) == [two.id]  # the person's own note
    assert len(ids(handled(client, search="NB-2345"))) == 2
    assert ids(handled(client, search="%")) == []
    assert len(ids(handled(client, action="suspension"))) == 2
    assert ids(handled(client, action="fine")) == []


def test_it_is_paged_and_a_page_past_the_end_shows_the_last_one(client, db, staff):
    cases = done_cases(client, db, staff, 11)
    first, second = handled(client), handled(client, page=2)
    assert len(first["items"]) == 10 and len(second["items"]) == 1 and first["total"] == 11
    assert {*ids(first), *ids(second)} == {c.id for c in cases}
    assert handled(client, page=99)["page"] == 2


def test_only_ground_staff_may_open_it_and_bad_choices_are_refused(client, db, staff):
    assert client.get(URL).status_code == 403  # the signed-in officer
    client.post("/api/auth/logout")
    assert client.get(URL).status_code == 401
    sign_in_as(client, "ground@sprpta.test")
    assert handled(client)["items"] == []
    for bad in ({"sort": "secret"}, {"show": "all_staff"}, {"period": "ever"}, {"action": "x"}, {"page": 0}):
        assert client.get(URL, params=bad).status_code == 422


# ---------------------------------------------------------------- the monthly work summary


def summary(client, month):
    return client.get(f"{URL}/summary", params={"month": month})


def pdf_text(response):
    assert response.status_code == 200 and response.headers["content-type"] == "application/pdf", response.text
    with pymupdf.open(stream=response.content) as pdf:
        return " ".join(" ".join(page.get_text() for page in pdf).split())


def test_the_summary_holds_the_persons_own_cases_of_that_month(client, db, staff):
    theirs = done_cases(client, db, staff, 1, login="ground2@sprpta.test")[0]
    sign_in_as(client, "gihan@sprpta.test")
    recent, older = done_cases(client, db, staff, 2)
    month = datetime.now(LOCAL).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    carried_out(db, older, month - timedelta(minutes=1))  # the last minute of the month before, in Sri Lankan time
    this_month, before = f"{month:%Y-%m}", f"{month - timedelta(days=1):%Y-%m}"
    assert handled(client)["months"] == [{"month": this_month, "cases": 1}, {"month": before, "cases": 1}]

    r = summary(client, this_month)
    text = pdf_text(r)
    assert f"sprpta-work-summary-{this_month}.pdf" in r.headers["content-disposition"]
    assert "Sunil Fernando" in text and f"{month:%B %Y}" in text and recent.reference_number in text
    assert older.reference_number not in text and theirs.reference_number not in text
    for private in ("Kamala Fernando", "0771234567", "Overtook on a blind bend"):
        assert private not in text
    assert older.reference_number in pdf_text(summary(client, before))
    exported = db.scalars(select(AuditLog).where(AuditLog.action == "report.export")).all()
    assert [a.details["month"] for a in exported] == [this_month, before]
    assert {a.actor_user_id for a in exported} == {staff.staff.id}


def test_a_long_month_prints_every_case():
    now = datetime.now(LOCAL)
    rows = [
        WorkRow(
            reference_number=f"SPRPTA-2026-{n:06d}", action="Fine", vehicle=None, area="Galle", decided_on=now,
            carried_out_on=now, approved_on=None, proof_files=0,
        )
        for n in range(80)
    ]
    with pymupdf.open(stream=work_summary_pdf.render("සුනිල් ප්‍රනාන්දු", now, rows, now)) as pdf:
        text = "".join(page.get_text() for page in pdf)
    assert all(row.reference_number in text for row in rows) and "Supervisor" in text


def test_the_summary_refuses_empty_or_bad_months_and_other_roles(client, db, staff):
    month = f"{datetime.now(LOCAL):%Y-%m}"
    assert summary(client, month).status_code == 403  # the signed-in officer
    client.post("/api/auth/logout")
    assert summary(client, month).status_code == 401
    sign_in_as(client, "ground@sprpta.test")
    nothing = summary(client, month)
    assert nothing.status_code == 404 and nothing.json()["detail"]["code"] == "no_work"
    for bad in ("2026-13", "2026-00", "0000-01", "2026", "december", "2026-12-01"):
        assert summary(client, bad).status_code == 422, bad
    assert db.scalar(select(AuditLog.id).where(AuditLog.action == "report.export")) is None
