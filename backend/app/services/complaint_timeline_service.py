"""The tracking timeline of one complaint: the stages it has really reached, with the time recorded for each.

Every date comes from the complaint's own timestamps or from the append-only audit log; nothing is estimated. A stage that
has not happened has no date. The detailed events are the audit rows, named in plain words. Read-only.
"""

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.core.enums import ComplaintStatus as S
from app.models import AuditLog, Complaint, ComplaintIntake, User
from app.schemas.l1_complaints import TimelineEvent, TimelineStage, Timeline
from app.services.auth_service import Principal
from app.services.complaint_intake_service import find_complaint

EVENT_WORDS = {
    "complaint.create": "Complaint entered as a draft",
    "complaint.submit_portal": "Submitted by the complainant on the portal",
    "complaint.withdraw_portal": "Deleted by the complainant",
    "complaint.bus_selected": "Bus chosen",
    "complaint.bus_cleared": "Bus cleared",
    "complaint.relink": "Bus link corrected",
    "complaint.update": "Complaint details updated",
    "complaint.incomplete": "Marked incomplete: waiting for missing details",
    "complaint.forward": "Registered and forwarded to the Level 2 officer",
    "complaint.reject": "Rejected by the Level 1 officer",
    "complaint.review_start": "Level 2 officer started the investigation",
    "complaint.review": "Level 2 officer reviewed the case",
    "complaint.ai_suggestion": "Suggestion requested from the assistant",
    "complaint.ai_suggestion_followed": "Assistant suggestion followed in the decision",
    "complaint.escalate": "Escalated to the Level 3 chairman",
    "attachment.add": "Evidence added",
    "attachment.remove": "Evidence removed",
    "duplicate.decide": "Possible duplicate checked",
    "decision.create": "Decision made",
    "decision.update": "Decision updated",
    "decision.correct": "Decision corrected",
    "implementation.mark_done": "Action carried out and recorded",
    "intake.analyze": "Complaint text analysed",
    "intake.reanalyze": "Complaint text analysed again",
    "intake.correct": "Reading corrected by the officer",
    "intake.link": "Reading linked to the complaint",
}
PAGE_SIZE = 100


def _stage(key, label, at, state, note=None):
    return TimelineStage(key=key, label=label, at=at.isoformat() if at else None, state=state, note=note)


def timeline(db: Session, principal: Principal, complaint_id: int) -> Timeline:
    c: Complaint = find_complaint(db, complaint_id)
    mine = select(ComplaintIntake.id).where(ComplaintIntake.complaint_id == c.id, ComplaintIntake.created_by == principal.id)
    where = or_(AuditLog.complaint_id == c.id, and_(AuditLog.entity_type == "complaint_intake", AuditLog.entity_id.in_(mine)))
    rows = db.execute(
        select(AuditLog, User.full_name).outerjoin(User, User.id == AuditLog.actor_user_id).where(where).order_by(AuditLog.id).limit(PAGE_SIZE)
    ).all()
    events = [
        TimelineEvent(
            id=row.id,
            at=row.occurred_at.isoformat(),
            text=EVENT_WORDS.get(row.action, row.action.replace(".", " ").replace("_", " ").capitalize()),
            actor=name if row.actor_user_id else "Complainant",
            reason=row.reason,
        )
        for row, name in rows
    ]

    st = c.status
    rejected = st == S.REJECTED
    registered = c.registered_at is not None
    stages = [
        _stage("received", "Complaint received", c.created_at, "done"),
        _stage("registered", "Registered and checked", c.registered_at, "done" if registered else ("current" if st in (S.DRAFT, S.SUBMITTED, S.INCOMPLETE) else "waiting"),
               "Waiting for missing details; the time clock is paused." if st == S.INCOMPLETE else None),
    ]
    if rejected:
        stages.append(_stage("rejected", "Rejected", c.rejected_at, "done", c.rejection_reason))
    else:
        def state(done_at, active):
            return "done" if done_at else ("current" if st in active else "waiting")

        stages += [
            _stage("forwarded", "Forwarded to the Level 2 officer", c.forwarded_at, state(c.forwarded_at, (S.FORWARDED,))),
            _stage("review", "Under investigation", c.review_started_at, state(c.review_started_at, (S.UNDER_REVIEW, S.ESCALATED))),
            _stage("escalated", "Escalated to Level 3", c.escalated_at, "done" if c.escalated_at else "skipped",
                   None if c.escalated_at else "Only when a case is escalated."),
            _stage("decided", "Decision made", c.decided_at, state(c.decided_at, (S.AWAITING_IMPLEMENTATION,))),
            _stage("implemented", "Action carried out", c.done_at, state(c.done_at, (S.AWAITING_IMPLEMENTATION, S.DONE_AWAITING_APPROVAL))),
            _stage("closed", "Closed", c.closed_at, state(c.closed_at, (S.DONE_AWAITING_APPROVAL,))),
        ]
    return Timeline(
        status=st.value, reference=c.reference_number, paused=c.paused_since is not None, stages=stages, events=events,
    )
