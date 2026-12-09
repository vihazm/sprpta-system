"""The Level 2 area report (/api/l2/reports) and its PDF and CSV downloads."""

from datetime import datetime, time, timedelta

from sqlalchemy import select

from app.core.enums import ComplaintStatus, DecisionAction, DecisionOutcome
from app.core.timezone import LOCAL
from app.models import AuditLog, CaseDecision
from tests.conftest import sign_in
from tests.test_l2_cases import area, forwarded  # noqa: F401  (area is a fixture)

REPORTS = "/api/l2/reports"
TODAY = datetime.now(LOCAL).date()
FROM = TODAY - timedelta(days=9)  # a period of ten days
PARAMS = {"date_from": FROM.isoformat(), "date_to": TODAY.isoformat()}
START = datetime.combine(FROM, time(), LOCAL)  # the first moment of the period


def at(days_ago: float) -> datetime:
    return datetime.now(LOCAL) - timedelta(days=days_ago)


def decided(db, s, case, *, outcome: DecisionOutcome, action: DecisionAction, days_ago: float):
    case.status = ComplaintStatus.AWAITING_IMPLEMENTATION
    case.decided_at = at(days_ago)
    db.add(
        CaseDecision(
            complaint_id=case.id, decided_by_user_id=s.officer.id, action=action, outcome=outcome, reasoning="Because."
        )
    )
    db.commit()


def seeded(db, s):
    """Two cases received in the period and two before it; two decided in the period (one late); one closed."""
    on_time = forwarded(db, s, age=timedelta(days=3))  # received in the period, decided a day later
    decided(db, s, on_time, outcome=DecisionOutcome.SUBSTANTIATED, action=DecisionAction.SUSPENSION, days_ago=2)
    late = forwarded(db, s, severity=s.critical, age=timedelta(days=15))  # received in the previous period
    decided(db, s, late, outcome=DecisionOutcome.NOT_SUBSTANTIATED, action=DecisionAction.WARNING, days_ago=5)
    forwarded(db, s, registered_at=START, forwarded_at=START)  # on the first day of the period: counted in it
    forwarded(db, s, registered_at=START - timedelta(seconds=1), forwarded_at=START - timedelta(seconds=1))  # not
    forwarded(db, s, status=ComplaintStatus.CLOSED, age=timedelta(days=4), closed_at=at(1))
    forwarded(db, s, area=s.matara, vehicle=s.other_bus, age=timedelta(days=3))  # another area's case


def test_only_area_officers_may_open_the_reports(client, db, area):
    client.post("/api/auth/logout")
    assert client.get(REPORTS, params=PARAMS).status_code == 401
    sign_in(client, "office@sprpta.test")
    for path in ("", "/pdf", "/csv"):
        assert client.get(REPORTS + path, params=PARAMS).status_code == 403


def test_the_figures_match_the_cases_and_the_previous_period(client, db, area):
    seeded(db, area)
    body = client.get(REPORTS, params=PARAMS).json()
    assert body["area"] == "Galle"
    assert body["previous_from"] == (FROM - timedelta(days=10)).isoformat()
    assert body["previous_to"] == (FROM - timedelta(days=1)).isoformat()
    assert body["received"] == {"current": 3, "previous": 2}  # the case at the very start counts, one second before not
    assert body["decided"] == {"current": 2, "previous": 0}
    assert body["closed"] == {"current": 1, "previous": 0}
    assert body["escalated"] == {"current": 0, "previous": 0}
    assert body["overdue_now"] == 1  # the critical case decided long ago, still waiting for the ground staff
    assert body["average_decide_days"]["current"] == 5.5 and body["average_decide_days"]["previous"] is None
    assert body["on_time_percent"]["current"] == 50.0  # one of the two was decided inside its decide-by target


def test_the_breakdowns_count_categories_severities_outcomes_and_actions(client, db, area):
    seeded(db, area)
    body = client.get(REPORTS, params=PARAMS).json()

    def rows(name):
        return {r["key"]: (r["current"], r["previous"]) for r in body[name]}

    assert rows("by_category") == {"Reckless driving": (3, 2)}
    assert rows("by_severity") == {"Critical": (0, 1), "Low": (3, 1)}
    assert [r["key"] for r in body["by_severity"]] == ["Critical", "Low"]  # in rank order
    assert rows("by_outcome") == {"substantiated": (1, 0), "not_substantiated": (1, 0)}
    assert rows("by_action") == {"suspension": (1, 0), "warning": (1, 0)}
    assert {r["label"] for r in body["by_outcome"]} == {"Substantiated", "Not substantiated"}


def test_another_areas_cases_never_appear(client, db, area):
    forwarded(db, area, area=area.matara, vehicle=area.other_bus, age=timedelta(days=2))
    body = client.get(REPORTS, params=PARAMS).json()
    assert body["received"] == {"current": 0, "previous": 0}
    assert body["by_category"] == [] and body["overdue_now"] == 0


def test_a_bad_period_is_refused_with_a_clear_message(client, db, area):
    def refused(**dates):
        r = client.get(REPORTS, params=dates)
        assert r.status_code == 422, dates
        return r.json()["detail"]

    assert refused(date_from=TODAY.isoformat(), date_to=(TODAY - timedelta(days=1)).isoformat())["code"] == "bad_period"
    assert "not happened" in refused(date_from=TODAY.isoformat(), date_to=(TODAY + timedelta(days=1)).isoformat())["message"]
    too_long = (TODAY - timedelta(days=366)).isoformat()  # 367 days with today
    assert "at most 366" in refused(date_from=too_long, date_to=TODAY.isoformat())["message"]
    just_fits = (TODAY - timedelta(days=365)).isoformat()
    assert client.get(REPORTS, params={"date_from": just_fits, "date_to": TODAY.isoformat()}).status_code == 200
    assert client.get(REPORTS, params={"date_from": "2026-01-01"}).status_code == 422  # both dates are needed


def test_the_pdf_is_a_pdf_and_the_download_is_audited(client, db, area):
    seeded(db, area)
    r = client.get(f"{REPORTS}/pdf", params=PARAMS)
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
    assert r.headers["content-type"] == "application/pdf" and "attachment" in r.headers["content-disposition"]
    audit = db.scalar(select(AuditLog).where(AuditLog.action == "report.export"))
    assert audit.actor_user_id == area.officer.id
    assert audit.details["format"] == "pdf" and audit.details["area_id"] == area.galle.id
    assert audit.details["date_from"] == FROM.isoformat()


def test_the_csv_has_the_header_and_the_rows_and_is_audited(client, db, area):
    seeded(db, area)
    r = client.get(f"{REPORTS}/csv", params=PARAMS)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    lines = r.content.decode("utf-8-sig").splitlines()
    assert lines[0] == "Section,Item,This period,Previous period"
    assert "Period,Area,Galle," in lines
    assert "Summary,Received,3,2" in lines and "Summary,Decided,2,0" in lines and "Summary,Overdue now,1," in lines
    assert "By decision outcome,Substantiated,1,0" in lines and "Actions taken,Suspension,1,0" in lines
    assert "By severity,Critical,0,1" in lines
    assert db.scalar(select(AuditLog).where(AuditLog.action == "report.export")).details["format"] == "csv"


def test_a_refused_period_is_not_audited_and_a_download_holds_no_personal_data(client, db, area):
    seeded(db, area)
    assert client.get(f"{REPORTS}/csv", params={"date_from": TODAY.isoformat(), "date_to": FROM.isoformat()}).status_code == 422
    assert db.scalar(select(AuditLog).where(AuditLog.action == "report.export")) is None
    text = client.get(f"{REPORTS}/csv", params=PARAMS).text
    for private in ("Kamala", "0771234567", "Nimal", "NB-2345"):
        assert private not in text


def test_the_pdf_prints_sinhala_and_tamil_category_names(client, db, area):
    area.category.name = "වේගයෙන් රිය පැදවීම / அதிவேகம்"
    db.commit()
    forwarded(db, area, age=timedelta(days=1))
    r = client.get(f"{REPORTS}/pdf", params=PARAMS)
    assert r.status_code == 200 and r.content.startswith(b"%PDF")
