"""The implementing (ground-level) staff portal (UC-IS-01 to UC-IS-03).

They look a case up by its ID (the one on the solution document), see what was decided, and once the action has been
carried out they mark it done with a note. The case then waits for approval: the area officer's, or the Chairman's if it was escalated.

Only cases that have a solution document can be found: the staff never see a case still being decided. They get no
personal data of the complainant, and the only files they can open are the solution document, which is written for
them, and the proof they added themselves.
"""

import re
from datetime import date, datetime, time
from pathlib import Path
from typing import BinaryIO

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import ComplaintStatus
from app.core.rate_limit import case_searches
from app.core.timezone import LOCAL
from app.models import (
    Area,
    CaseDecision,
    Complaint,
    ComplaintAttachment,
    ImplementationRecord,
    Person,
    RouteStand,
    Severity,
    SolutionDocument,
    User,
    Vehicle,
    ComplaintTargetType,
)
from app.schemas.is_cases import CloseBy, DoneRecord, IsCase, MarkDoneBody, ProofFile
from app.services import audit_service
from app.services import l2_case_service as targets
from app.services import complaint_attachment_service as attachments
from app.services.auth_service import Principal
from app.services.complaint_intake_service import ComplaintError

PROOF = "Proof of implementation"  # the description that marks a file as proof from the ground staff

# A case has a solution document from Awaiting implementation onward, but an escalated case that Level 3 has not
# decided yet has none, so it is not found here.
VISIBLE = (
    ComplaintStatus.AWAITING_IMPLEMENTATION,
    ComplaintStatus.DONE_AWAITING_APPROVAL,
    ComplaintStatus.CLOSED,
)
LABEL = {
    ComplaintStatus.AWAITING_IMPLEMENTATION: "Awaiting implementation",
    ComplaintStatus.DONE_AWAITING_APPROVAL: "Done, awaiting approval",
    ComplaintStatus.CLOSED: "Closed",
}
ACTION_LABEL = {
    "warning": "Warning",
    "fine": "Fine",
    "suspension": "Suspension",
    "legal_action": "Legal action",
    "no_action": "No action",
}


def _not_found() -> ComplaintError:
    return ComplaintError(404, "not_found", "No case was found for that ID. Check the case ID on the document.")


# ---------------------------------------------------------------- finding a case


def _case_id(text: str) -> int | None:
    """The case number inside whatever was typed: "123", "000123" or "SPRPTA-2026-000123"."""
    found = re.search(r"(\d+)\s*$", text.strip())
    return int(found.group(1)) if found else None


def _may_see(db: Session, c: Complaint, staff: Principal) -> bool:
    """A case still waiting to be carried out, or one this staff member marked done. Nothing else, so case numbers
    cannot be walked through to read other people's finished cases."""
    if c.status == ComplaintStatus.AWAITING_IMPLEMENTATION:
        return True
    done_by = db.scalar(select(ImplementationRecord.done_by_user_id).where(ImplementationRecord.complaint_id == c.id))
    return done_by == staff.id


def find(db: Session, staff: Principal, text: str) -> Complaint:
    typed = text.strip()
    case_id = _case_id(typed)
    c = db.get(Complaint, case_id) if case_id is not None and case_id < 2**62 else None
    if c is None or c.status not in VISIBLE or c.reference_number is None or not _may_see(db, c, staff):
        raise _not_found()
    # A full reference that does not match the case (a wrong year, for example) is a typing mistake, not a match.
    if typed and not typed.isdigit() and typed.casefold() != c.reference_number.casefold():
        raise _not_found()
    return c


def _own(db: Session, staff: Principal, complaint_id: int, *, lock: bool = False) -> Complaint:
    query = select(Complaint).where(Complaint.id == complaint_id, Complaint.status.in_(VISIBLE))
    c = db.scalar(query.with_for_update() if lock else query)
    if c is None or not _may_see(db, c, staff):
        raise _not_found()
    return c


def _stored(relative: str) -> Path:
    """Where a stored file is, never outside the file storage."""
    root = attachments.storage_root().resolve()
    path = (root / relative).resolve()
    if root not in path.parents:
        raise ComplaintError(404, "not_found", "That file does not exist.")
    return path


# ---------------------------------------------------------------- showing it


def _name(db: Session, model, row_id: int | None, attribute: str = "name") -> str | None:
    return db.scalar(select(getattr(model, attribute)).where(model.id == row_id)) if row_id else None


def _proof_of(db: Session, c: Complaint) -> list[ProofFile]:
    rows = db.scalars(
        select(ComplaintAttachment)
        .where(
            ComplaintAttachment.complaint_id == c.id,
            ComplaintAttachment.description == PROOF,
            ComplaintAttachment.removed_at.is_(None),
        )
        .order_by(ComplaintAttachment.id)
    )
    return [ProofFile.model_validate(a, from_attributes=True) for a in rows]


def _close_by(db: Session, c: Complaint) -> CloseBy | None:
    """The same close-by target the officer (or Level 3, for an escalated case) sees."""
    if c.status != ComplaintStatus.AWAITING_IMPLEMENTATION:
        return None
    due = db.scalar(
        select(targets.due_at(level3=c.escalated_at is not None))
        .select_from(Complaint)
        .join(Severity, Severity.id == Complaint.severity_id)
        .where(Complaint.id == c.id)
    )
    if due is None:
        return None
    now = datetime.now(LOCAL)
    return CloseBy(
        at=due, days_left=targets.days_left(due, now), overdue=due < now, due_soon=targets.is_due_soon(due, now)
    )


def _out(db: Session, c: Complaint, staff: Principal) -> IsCase:
    decision = db.scalar(select(CaseDecision).where(CaseDecision.complaint_id == c.id))
    document = db.scalar(select(SolutionDocument).where(SolutionDocument.complaint_id == c.id))
    record = db.scalar(select(ImplementationRecord).where(ImplementationRecord.complaint_id == c.id))
    vehicle = db.get(Vehicle, c.vehicle_id) if c.vehicle_id else None
    kind = _name(db, ComplaintTargetType, c.target_type_id)
    person = _name(db, Person, c.subject_person_id, "full_name") or c.subject_person_text
    return IsCase(
        id=c.id,
        reference_number=c.reference_number,
        subject=c.subject,
        status=c.status,
        status_label=LABEL[c.status],
        action=ACTION_LABEL.get(decision.action.value, decision.action.value) if decision else "",
        instruction=document.solution_details if document else "",
        about=" – ".join(filter(None, [kind, person])) or None,
        vehicle=vehicle.vehicle_number if vehicle else c.vehicle_number_entered,
        route_stand=_name(db, RouteStand, c.route_stand_id),
        area=_name(db, Area, c.area_id),
        close_by=_close_by(db, c),
        has_document=document is not None,
        can_mark_done=c.status == ComplaintStatus.AWAITING_IMPLEMENTATION,
        done=DoneRecord(
            done_by=db.scalar(select(User.full_name).where(User.id == record.done_by_user_id)) or "",
            carried_out_on=record.done_at,
            note=record.done_note,
            proof=_proof_of(db, c),
            approved=record.approved_at is not None,
            approved_on=record.approved_at,
        )
        if record
        else None,
        can_add_proof=bool(
            record
            and record.done_by_user_id == staff.id
            and record.approved_at is None
            and c.status == ComplaintStatus.DONE_AWAITING_APPROVAL
        ),
    )


def search(db: Session, staff: Principal, text: str) -> IsCase:
    key = f"staff:{staff.id}"
    wait = case_searches.retry_after(key)
    if wait:
        raise ComplaintError(
            429, "too_many_searches", f"Too many searches. Please wait {max(1, wait // 60 + 1)} minute(s) and try again."
        )
    case_searches.record_failure(key)
    return _out(db, find(db, staff, text), staff)


def get(db: Session, staff: Principal, complaint_id: int) -> IsCase:
    return _out(db, _own(db, staff, complaint_id), staff)


# ---------------------------------------------------------------- the solution document


def solution_document(db: Session, staff: Principal, complaint_id: int) -> tuple[Path, str]:
    """The PDF Level 2 or 3 made for this case. Who opened it is kept in the audit trail, as it is for the officers."""
    c = _own(db, staff, complaint_id)
    document = db.scalar(select(SolutionDocument).where(SolutionDocument.complaint_id == c.id))
    if document is None:
        raise ComplaintError(404, "not_found", "This case has no solution document yet.")
    path = _stored(document.pdf_path)
    if path.is_file():
        audit_service.record(
            db, staff, action="solution_document.view", entity_type="solution_documents", entity_id=document.id,
            complaint_id=c.id,
        )
        db.commit()
    return path, f"Solution document {c.reference_number}.pdf"


# ---------------------------------------------------------------- marking it done


def _done_moment(day: date | None, document: SolutionDocument) -> datetime:
    """When the action was carried out: now, or noon of an earlier day the staff member chose."""
    now = datetime.now(LOCAL)
    if day is None or day == now.date():
        return now
    if day > now.date():
        raise ComplaintError(422, "future_date", "The date cannot be in the future.")
    if day < document.generated_at.astimezone(LOCAL).date():
        raise ComplaintError(422, "before_decision", "It cannot be carried out before the solution document was made.")
    return datetime.combine(day, time(12, 0), LOCAL)


def mark_done(db: Session, staff: Principal, complaint_id: int, body: MarkDoneBody) -> IsCase:
    """Record that the action was carried out. The case then waits for the officer's approval."""
    c = _own(db, staff, complaint_id, lock=True)
    if c.status != ComplaintStatus.AWAITING_IMPLEMENTATION:
        raise ComplaintError(
            409, "not_pending", "This case is not waiting for implementation, so it cannot be marked as done."
        )
    document = db.scalar(select(SolutionDocument).where(SolutionDocument.complaint_id == c.id))
    if document is None:
        raise ComplaintError(409, "no_document", "This case has no solution document yet.")
    moment = _done_moment(body.carried_out_on, document)
    note = body.note.strip()

    db.add(
        ImplementationRecord(
            complaint_id=c.id,
            solution_document_id=document.id,
            done_by_user_id=staff.id,
            done_note=note,
            done_at=moment,
        )
    )
    audit_service.record(
        db, staff, action="implementation.mark_done", entity_type="complaints", entity_id=c.id, complaint_id=c.id,
        from_status=c.status, to_status=ComplaintStatus.DONE_AWAITING_APPROVAL, reason=note,
        details={"carried_out_on": moment.date().isoformat()},
    )
    c.status = ComplaintStatus.DONE_AWAITING_APPROVAL
    c.done_at = moment
    db.commit()
    return _out(db, c, staff)


# ---------------------------------------------------------------- proof files


def add_proof(
    db: Session, staff: Principal, complaint_id: int, *, file: BinaryIO, file_name: str, mime_type: str
) -> ProofFile:
    """A photo or receipt that shows the action was carried out. Only the person who marked it done, until approval."""
    c = _own(db, staff, complaint_id, lock=True)
    record = db.scalar(select(ImplementationRecord).where(ImplementationRecord.complaint_id == c.id))
    if (
        record is None
        or record.done_by_user_id != staff.id
        or record.approved_at is not None
        or c.status != ComplaintStatus.DONE_AWAITING_APPROVAL
    ):
        raise ComplaintError(409, "no_proof_now", "Proof can only be added by the person who marked the case done, before it is approved.")
    saved = attachments.store_attachment(
        db, staff, c, file=file, file_name=file_name, mime_type=mime_type, description=PROOF
    )
    return ProofFile.model_validate(saved, from_attributes=True)


def open_proof(db: Session, staff: Principal, complaint_id: int, attachment_id: int) -> tuple[Path, str, str]:
    c = _own(db, staff, complaint_id)
    a = db.scalar(
        select(ComplaintAttachment).where(
            ComplaintAttachment.id == attachment_id,
            ComplaintAttachment.complaint_id == c.id,
            ComplaintAttachment.description == PROOF,
            ComplaintAttachment.removed_at.is_(None),
        )
    )
    if a is None:  # the complainant's own files are never shown here
        raise ComplaintError(404, "not_found", "That file does not exist.")
    return _stored(a.storage_path), a.file_name, a.mime_type
