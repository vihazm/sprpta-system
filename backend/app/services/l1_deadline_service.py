"""Which cases still with Level 1 are late, due today or waiting. Worked out when read; nothing is stored.

The "forward by" days are the ones Admin sets for each severity (System Flow Document 5.4), a case without a
severity getting the longest. They count from registration, or from the day of entry while a case has no
reference number yet. An incomplete case has its clock paused, so it waits and is never late.
"""

from datetime import datetime, time, timedelta

from sqlalchemy import DateTime, case, func, select, type_coerce
from sqlalchemy.orm import Session

from app.core.enums import ComplaintStatus
from app.core.timezone import LOCAL
from app.models import Complaint, Severity
from app.schemas.l1_deadlines import DeadlineCase, Deadlines
from app.services.complaint_list_service import OPEN_AT_LEVEL_ONE

LIMIT = 8


def deadlines(db: Session) -> Deadlines:
    today = datetime.combine(datetime.now(LOCAL).date(), time.min, LOCAL)
    longest = db.scalar(select(func.max(Severity.forward_days)).where(Severity.is_active)) or 0
    due = type_coerce(
        func.coalesce(Complaint.registered_at, Complaint.created_at)
        + Complaint.paused_total
        + func.make_interval(0, 0, 0, func.coalesce(Severity.forward_days, longest)),
        DateTime(timezone=True),
    )
    paused = Complaint.status == ComplaintStatus.INCOMPLETE
    state = case(
        (paused, "waiting"), (due < today, "late"), (due < today + timedelta(days=1), "due_today"), else_="waiting"
    )
    urgency = case((state == "late", 0), (state == "due_today", 1), else_=2)

    def open_cases(*columns):
        return (
            select(*columns)
            .select_from(Complaint)
            .outerjoin(Severity, Severity.id == Complaint.severity_id)
            .where(Complaint.status.in_(OPEN_AT_LEVEL_ONE), Complaint.withdrawn_at.is_(None))
        )

    grouped = open_cases(state.label("state")).subquery()
    counts = dict(db.execute(select(grouped.c.state, func.count()).group_by(grouped.c.state)).all())
    rows = db.execute(
        open_cases(Complaint, state, due).order_by(urgency, paused, due, Complaint.id).limit(LIMIT)
    ).all()

    return Deadlines(
        late=counts.get("late", 0),
        due_today=counts.get("due_today", 0),
        waiting=counts.get("waiting", 0),
        cases=[
            DeadlineCase(
                id=c.id,
                reference_number=c.reference_number,
                subject=c.subject,
                status=c.status,
                state=found,
                due_date=None if c.status == ComplaintStatus.INCOMPLETE else when.astimezone(LOCAL).date(),
            )
            for c, found, when in rows
        ],
    )
