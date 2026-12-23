"""Keeps the originals given to the complaint reader, their readings and the officer's corrections.

An officer sees only their own. Nothing here creates, changes or moves a complaint.
"""

import hashlib
from datetime import datetime
from decimal import Decimal, InvalidOperation

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.enums import ComplaintStatus
from app.core.timezone import LOCAL
from app.models import Complaint, ComplaintIntake, IntakeCorrection, IntakeReading
from app.schemas.l1_intake import MAX_TEXT, IntakeOut, IntakeSummary
from app.services import audit_service, intake_reader, intake_sources
from app.services.auth_service import Principal
from app.services.complaint_intake_service import ComplaintError, find_editable

# A field of a reading and the complaint column it ends up in.
_COLUMNS = {
    "vehicle_number": "vehicle_number_entered",
    "date": "complaint_date",
    "incident_time": "incident_time",
    "name": "complainant_name",
    "mobile": "contact_phone",
    "email": "contact_email",
    "category_id": "category_id",
    "subject": "subject",
    "description": "description",
    "driver_name": "reported_driver_name",
    "conductor_name": "reported_conductor_name",
    "route_number": "reported_route_number",
    "origin": "reported_origin",
    "destination": "reported_destination",
    "fare": "reported_fare",
    "ticket_number": "reported_ticket_number",
}


def _content(intake: ComplaintIntake) -> tuple[str, intake_sources.Email | None]:
    """The text to read: the stored text, or the body of the stored email."""
    if intake.source_type != "email":
        return intake.original.decode("utf-8"), None
    email = intake_sources.parse_email(intake.original)
    return email.body[:MAX_TEXT] or email.subject, email


def _read(db: Session, intake: ComplaintIntake, version: int) -> IntakeReading:
    text, email = _content(intake)
    reader, fields = intake_reader.read(db, text, datetime.now(LOCAL).date())
    if email is not None:  # the headers say who wrote and what it is about
        headers = {
            "subject": email.subject[:200],
            "name": email.sender_name[:120],
            "email": email.sender_address,
        }
        fields |= {k: v for k, v in headers.items() if v}
    reading = IntakeReading(intake_id=intake.id, version=version, reader=reader, fields=fields)
    db.add(reading)
    return reading


def _latest(db: Session, intake_id: int) -> IntakeReading:
    return db.scalar(
        select(IntakeReading).where(IntakeReading.intake_id == intake_id).order_by(IntakeReading.version.desc()).limit(1)
    )


def _out(intake: ComplaintIntake, reading: IntakeReading) -> IntakeOut:
    text, email = _content(intake)
    return IntakeOut(
        id=intake.id,
        source_type=intake.source_type,
        received_on=intake.received_on,
        original_text=text,
        attachment_names=email.attachments if email else [],
        version=reading.version,
        reader=reading.reader,
        fields=reading.fields,
    )


def _mine(db: Session, principal: Principal, intake_id: int, *, lock: bool = False) -> ComplaintIntake:
    query = select(ComplaintIntake).where(
        ComplaintIntake.id == intake_id, ComplaintIntake.created_by_user_id == principal.id
    )
    intake = db.scalar(query.with_for_update() if lock else query)
    if intake is None:
        raise ComplaintError(404, "not_found", "That reading does not exist.")
    return intake


def _audit(db: Session, principal: Principal, action: str, intake: ComplaintIntake, **details) -> None:
    audit_service.record(
        db, principal, action=action, entity_type="complaint_intakes", entity_id=intake.id,
        complaint_id=intake.complaint_id, details={"source_type": intake.source_type, **details},
    )


def analyze(db: Session, principal: Principal, source_type: str, original: bytes) -> IntakeOut:
    content_hash = hashlib.sha256(original).hexdigest()
    message_id = None
    received_on = datetime.now(LOCAL).date()
    if source_type == "email":
        email = intake_sources.parse_email(original)
        if not (email.body or email.subject):
            raise ComplaintError(422, "empty_email", "That email has no text to read.")
        message_id, received_on = email.message_id, email.received_on or received_on
        same = [ComplaintIntake.content_hash == content_hash]
        if message_id:
            same.append(ComplaintIntake.message_id == message_id)
        if db.scalar(select(ComplaintIntake.id).where(ComplaintIntake.source_type == "email", or_(*same)).limit(1)):
            raise ComplaintError(409, "already_imported", "That email has already been imported.")

    intake = ComplaintIntake(
        source_type=source_type, original=original, content_hash=content_hash, message_id=message_id,
        received_on=received_on, created_by_user_id=principal.id,
    )
    db.add(intake)
    try:
        db.flush()
    except IntegrityError:  # the same email arrived twice at once
        db.rollback()
        raise ComplaintError(409, "already_imported", "That email has already been imported.") from None
    reading = _read(db, intake, 1)
    _audit(db, principal, "intake.analyze", intake, reader=reading.reader)
    db.commit()
    return _out(intake, reading)


def reanalyze(db: Session, principal: Principal, intake_id: int) -> IntakeOut:
    intake = _mine(db, principal, intake_id, lock=True)
    reading = _read(db, intake, _latest(db, intake.id).version + 1)
    _audit(db, principal, "intake.reanalyze", intake, reader=reading.reader, version=reading.version)
    db.commit()
    return _out(intake, reading)


def get(db: Session, principal: Principal, intake_id: int) -> IntakeOut:
    intake = _mine(db, principal, intake_id)
    return _out(intake, _latest(db, intake.id))


def waiting(db: Session, principal: Principal) -> list[IntakeSummary]:
    """The officer's readings not yet used for a complaint, newest first."""
    rows = db.scalars(
        select(ComplaintIntake)
        .where(ComplaintIntake.created_by_user_id == principal.id, ComplaintIntake.complaint_id.is_(None))
        .order_by(ComplaintIntake.id.desc())
        .limit(10)
    )
    return [
        IntakeSummary(
            id=row.id, source_type=row.source_type, created_at=row.created_at,
            preview=(_latest(db, row.id).fields.get("subject") or "No subject")[:80],
        )
        for row in rows
    ]


def _comparable(field: str, value) -> str:
    """One spelling for a value, so that the same value read and saved compares equal."""
    if value is None or value == "":
        return ""
    if field == "vehicle_number":
        return "".join(str(value).split()).replace("-", "").upper()
    if field == "incident_time":
        return str(value)[:5]
    if field == "fare":
        try:
            return f"{Decimal(str(value)):.2f}"
        except InvalidOperation:
            return str(value)
    return str(value).replace("\r\n", "\n").strip()


def link(db: Session, principal: Principal, intake_id: int, complaint_id: int) -> None:
    """Tie a reading to the draft or incomplete complaint made from it, and note what the officer changed.

    Called again after each save of the same complaint, so later corrections are kept as well.
    """
    intake = _mine(db, principal, intake_id, lock=True)
    if intake.complaint_id not in (None, complaint_id):
        raise ComplaintError(409, "already_linked", "That reading is already used for another complaint.")
    complaint = find_editable(db, complaint_id)
    if complaint.status not in (ComplaintStatus.DRAFT, ComplaintStatus.INCOMPLETE):
        raise ComplaintError(409, "not_a_draft", "A reading can only be used for a draft or incomplete complaint.")
    intake.complaint_id = complaint_id
    _record_corrections(db, principal, intake, complaint)
    db.commit()


def note_corrections(db: Session, principal: Principal, complaint_id: int) -> None:
    """After a complaint is changed: note how it now differs from any reading it was made from."""
    complaint = db.get(Complaint, complaint_id)
    for intake in db.scalars(select(ComplaintIntake).where(ComplaintIntake.complaint_id == complaint_id)):
        _record_corrections(db, principal, intake, complaint)
    db.commit()


def _record_corrections(db: Session, principal: Principal, intake: ComplaintIntake, complaint: Complaint) -> None:
    noted = dict(
        db.execute(
            select(IntakeCorrection.field, IntakeCorrection.corrected_value)
            .where(IntakeCorrection.intake_id == intake.id)
            .order_by(IntakeCorrection.id)
        ).all()
    )
    changed = []
    for name, value in _latest(db, intake.id).fields.items():
        read_value = _comparable(name, value)
        saved = _comparable(name, getattr(complaint, _COLUMNS[name]))
        if saved != noted.get(name, read_value):
            db.add(
                IntakeCorrection(
                    intake_id=intake.id, field=name, read_value=read_value, corrected_value=saved,
                    corrected_by_user_id=principal.id,
                )
            )
            changed.append(name)
    if changed:
        db.flush()
        _audit(db, principal, "intake.correct", intake, fields=changed)

