"""One complaint as Level 1 reads it: the entry details and the statuses reached, with their dates.

It is built from the complaint itself. The case decision, its reasoning and any AI suggestion are never read.
"""

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import ComplaintStatus
from app.core.timezone import LOCAL
from app.models import AuditLog, Complaint, ComplaintMedium, RouteStand, Severity
from app.schemas.l1_complaint_view import ComplaintView, Detail, TimelineStep
from app.services import complaint_intake_service as intake
from app.services.complaint_list_service import OPEN_AT_LEVEL_ONE

_STATUS_NAMES = {
    ComplaintStatus.DRAFT: "Draft",
    ComplaintStatus.SUBMITTED: "Submitted",
    ComplaintStatus.INCOMPLETE: "Incomplete",
    ComplaintStatus.FORWARDED: "Forwarded",
    ComplaintStatus.UNDER_REVIEW: "Under review",
    ComplaintStatus.ESCALATED: "Escalated",
    ComplaintStatus.AWAITING_IMPLEMENTATION: "Awaiting implementation",
    ComplaintStatus.DONE_AWAITING_APPROVAL: "Done, awaiting approval",
    ComplaintStatus.CLOSED: "Closed",
    ComplaintStatus.REJECTED: "Rejected",
}


def _timeline(db: Session, complaint: Complaint) -> list[TimelineStep]:
    first = ComplaintStatus.SUBMITTED if complaint.submitted_via_portal else ComplaintStatus.DRAFT
    # "Incomplete" has no date column of its own (its pause is cleared on forwarding): the audit trail has it.
    incomplete = db.scalar(
        select(AuditLog.occurred_at)
        .where(AuditLog.complaint_id == complaint.id, AuditLog.to_status == ComplaintStatus.INCOMPLETE)
        .order_by(AuditLog.occurred_at)
        .limit(1)
    )
    reached: list[tuple[ComplaintStatus, datetime | None]] = [
        (first, complaint.created_at),
        (ComplaintStatus.INCOMPLETE, incomplete or complaint.paused_since),
        (ComplaintStatus.FORWARDED, complaint.forwarded_at),
        (ComplaintStatus.UNDER_REVIEW, complaint.review_started_at),
        (ComplaintStatus.ESCALATED, complaint.escalated_at),
        # A decision that needs nothing done closes the case, so there was no implementation stage.
        (
            ComplaintStatus.AWAITING_IMPLEMENTATION,
            complaint.decided_at
            if complaint.done_at or complaint.status == ComplaintStatus.AWAITING_IMPLEMENTATION
            else None,
        ),
        (ComplaintStatus.DONE_AWAITING_APPROVAL, complaint.done_at),
        (ComplaintStatus.CLOSED, complaint.closed_at),
        (ComplaintStatus.REJECTED, complaint.rejected_at),
    ]
    return [TimelineStep(status=_STATUS_NAMES[status], at=at) for status, at in reached if at]


def _name(db: Session, model, row_id: int | None) -> str | None:
    return db.scalar(select(model.name).where(model.id == row_id)) if row_id else None


def view(db: Session, complaint_id: int) -> ComplaintView:
    complaint = intake.find_complaint(db, complaint_id)
    if complaint.withdrawn_at is not None:
        raise intake.ComplaintError(404, "not_found", "That complaint does not exist.")
    entry = intake.get_complaint(db, complaint_id)
    reported = entry.reported
    contact = ", ".join(c for c in (entry.mobile, entry.email) if c)
    incident = entry.complaint_date.strftime("%d/%m/%Y") if entry.complaint_date else None
    if incident and entry.incident_time:
        incident += f", {entry.incident_time.strftime('%H:%M')}"

    rows = [
        ("Complainant", "Anonymous" if entry.is_anonymous else entry.complainant_name),
        ("Contact", contact),
        ("Complainant type", entry.complainant_type and entry.complainant_type.capitalize()),
        ("Medium", _name(db, ComplaintMedium, entry.medium_id)),
        ("Bus number", entry.vehicle_number),
        ("Route or stand", _name(db, RouteStand, entry.route_stand_id)),
        ("Area", entry.area_name),
        ("Incident", incident),
        ("Incident location", entry.incident_location),
        ("Complaint against", entry.target_name),
        ("Accused person", entry.subject_person_name),
        ("Issue category", entry.category_name),
        ("Severity", _name(db, Severity, entry.severity_id)),
        ("Subject", entry.subject),
        ("Area officer", entry.assigned_l2_name),
        ("Rejection reason", entry.rejection_reason),
        ("Duplicate of", entry.duplicate_of_reference),
        ("Driver name (reported)", reported.driver_name),
        ("Conductor name (reported)", reported.conductor_name),
        ("Owner name (reported)", reported.owner_name),
        ("Route number (reported)", reported.route_number),
        ("Route name (reported)", reported.route_name),
        ("Start (reported)", reported.origin),
        ("Destination (reported)", reported.destination),
        ("Fare (reported)", None if reported.fare is None else f"Rs. {reported.fare}"),
        ("Ticket number (reported)", reported.ticket_number),
        ("Special notes (reported)", reported.notes),
    ]
    return ComplaintView(
        id=complaint.id,
        reference_number=complaint.reference_number,
        status=_STATUS_NAMES[complaint.status],
        editable=complaint.status in OPEN_AT_LEVEL_ONE,
        details=[Detail(label=label, value=value) for label, value in rows if value],
        description=entry.description,
        attachments=[a.file_name for a in entry.attachments],
        timeline=[TimelineStep(status=s.status, at=s.at.astimezone(LOCAL)) for s in _timeline(db, complaint)],
    )
