"""The shared complaint intake pipeline: text, email (and later image) all go through run_pipeline.

Order: keep the original, normalise, detect the language, extract, suggest a category, list what is missing or
conflicting, store the reading as a numbered version, and hand it back for the officer to review. Nothing here
registers, rejects or forwards a complaint, and an officer's corrections are stored apart from the readings.
"""

import hashlib
import re
import time
import unicodedata
from email.utils import parseaddr
from datetime import date, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models import (
    ComplaintAiExtraction,
    ComplaintAiFeedback,
    ComplaintCategory,
    Severity,
    ComplaintIntake,
    ComplaintMedium,
    ComplaintTargetType,
)
from app.schemas.l1_intake import CorrectionOut, FeedbackBody, IntakeOut
from app.services import audit_service, llm_extractor
from app.services import complaint_classification_service as classification
from app.services import route_resolution_service as route_resolution
from app.services import complaint_analysis_service as reader
from app.services.auth_service import Principal
from app.services.complaint_intake_service import ComplaintError

RULES_VERSION = "rule-based-1"
LANGUAGE_CODE = {"English": "en", "Sinhala": "si", "Tamil": "ta", "Mixed": "mixed", "Unknown": "unknown"}
_TIME = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")
_ROW_FIELD = {"mobile": "contact_number", "fare": "fare_amount", "category": "category_id"}


def normalize(raw: str) -> str:
    """Unicode NFC and tidy whitespace. No word is removed, so the meaning cannot change."""
    text = unicodedata.normalize("NFC", raw)
    text = re.sub(r"[ \t\u00a0]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _fare(value: str | None) -> int | float | None:
    if not value:
        return None
    number = float(value)
    return int(number) if number.is_integer() else number


class Reading:
    """What one pass of the pipeline found."""

    def __init__(self, data, sources, missing, conflicts, warnings, engine, model_version, status, language, ms):
        self.data, self.sources, self.missing, self.conflicts = data, sources, missing, conflicts
        self.warnings, self.engine, self.model_version = warnings, engine, model_version
        self.status, self.language, self.ms = status, language, ms


_PLACE = r"[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}"
_AT_PLACE = re.compile(rf"\b(?:near|at)\s+({_PLACE}(?:\s+(?i:bus\s+stand|bus\s+stop|bus\s+station|junction|depot|stand|station))?)")
_FROM_TO = re.compile(rf"\bfrom\s+({_PLACE})\s+to\s+({_PLACE})")
_OWN_NAME = re.compile(r"(?i:\bmy name is|\bname\s*:)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,3})")
# Words that say who the complaint is about, in English, Sinhala and Tamil. Only these two roles are read from text:
# "owner" appears in too many unrelated sentences to be trusted.
_AGAINST = {
    "conductor": ("conductor", "කොන්දොස්තර", "நடத்துனர்"),
    "driver": ("driver", "රියදුරු", "ஓட்டுநர்"),
}
_NAMED = re.compile(r"(?i:\b(conductor|driver)\b)\s+(?:named|called|name is|by the name of)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})")
_TICKET_NO = re.compile(r"(?i:ticket\s*(?:no\.?|number|#)\s*:?)\s*([A-Za-z0-9-]{3,20})")
_TRISHAW = re.compile(r"(?i)\b(?:trishaw|tuk[- ]?tuk|three[- ]wheeler)\b")


def _read_patterns(text: str) -> tuple[dict[str, str | None], dict[str, str]]:
    """Values that are written in the complaint and follow a plain pattern. Each one is a quote of the text itself,
    so it is traceable; anything not found is simply absent."""
    found: dict[str, str | None] = {}
    quotes: dict[str, str] = {}
    if m := _AT_PLACE.search(text):
        found["incident_location"], quotes["incident_location"] = m.group(1), m.group(0)
    if m := _FROM_TO.search(text):
        found["origin"], found["destination"] = m.group(1), m.group(2)
        quotes["origin"] = quotes["destination"] = m.group(0)
    if m := _OWN_NAME.search(text):
        found["complainant_name"], quotes["complainant_name"] = m.group(1), m.group(0)
    lowered = text.lower()
    roles = [role for role, words in _AGAINST.items() if any(w in lowered for w in words)]
    if len(roles) == 1:  # both named: the officer decides
        found["complaint_against"] = roles[0].capitalize()
    for m in _NAMED.finditer(text):
        role = m.group(1).lower()
        found[f"reported_{role}_name"], quotes[f"reported_{role}_name"] = m.group(2), m.group(0)
    if m := _TICKET_NO.search(text):
        found["ticket_number"], quotes["ticket_number"] = m.group(1), m.group(0)
    if m := _TRISHAW.search(text):
        found["vehicle_type"], quotes["vehicle_type"] = "trishaw", m.group(0)
    return found, quotes


def _special_notes(data: dict[str, Any]) -> str | None:
    """A short note made only of values that were read from the complaint, so it states nothing the source does not.

    It repeats details that have no field of their own on the form (the journey, the time, the fare). It never
    says what happened or who was at fault.
    """
    parts: list[str] = []
    if data.get("origin") and data.get("destination"):
        parts.append(f"travelling from {data['origin']} to {data['destination']}")
    if data.get("incident_time"):
        parts.append(f"at about {data['incident_time']}")
    if data.get("fare_amount") is not None:
        parts.append(f"fare reported as LKR {data['fare_amount']:g}")
    if data.get("ticket_number"):
        parts.append(f"ticket number {data['ticket_number']}")
    return ("Passenger reports " + ", ".join(parts) + ".") if parts else None


def _resolve_target(db: Session, data: dict[str, Any]) -> None:
    """The official 'complaint against' row for what was read, or nothing. A new row is never made."""
    data["target_type_id"] = data["target_name"] = None
    said = (data.get("complaint_against") or "").lower()
    for code, words in _AGAINST.items():
        if code in said or any(w in said for w in words):
            row = db.scalar(select(ComplaintTargetType).where(ComplaintTargetType.code == code, ComplaintTargetType.is_active))
            if row:
                data["target_type_id"], data["target_name"] = row.id, row.name
            return


def _verify_route(db: Session, data: dict[str, Any], warnings: list[str]) -> None:
    """The route and district come from the registered records only. What the text says about them is checked against
    the records and, if it disagrees, the officer is warned; the records are what the form is filled with."""
    for key in ("verified_route_stand_id", "verified_route_number", "verified_route_name", "verified_area_id", "verified_area_name"):
        data[key] = None
    data["route_status"] = None
    if not data.get("bus_number"):
        return
    try:
        on = date.fromisoformat(data["incident_date"]) if data.get("incident_date") else None
    except ValueError:
        on = None
    found = route_resolution.resolve(db, data["bus_number"], on)
    data["route_status"] = found.status
    if found.route is not None:
        data["verified_route_stand_id"] = found.route.route_stand_id
        data["verified_route_number"] = found.route.route_number
        data["verified_route_name"] = found.route.route_name
    data["verified_area_id"], data["verified_area_name"] = found.area_id, found.area_name
    if found.status in ("no_route", "no_district", "multiple_routes"):
        warnings.append(found.message)
    said = " ".join(str(data.get(k) or "") for k in ("reported_route_number", "reported_route_name")).lower().strip()
    if found.route is not None and said and found.route.route_name.lower() not in said and not (
        found.route.route_number and found.route.route_number.lower() in said.split()
    ):
        warnings.append(
            f"The complaint mentions route '{said}', but the registered route of {data['bus_number']} is "
            f"{found.route.route_name} ({found.area_name}). The registered route is used; please check."
        )


def run_pipeline(
    db: Session, text: str, *, known_date: date | None = None, header_email: str | None = None, header_name: str | None = None
) -> Reading:
    started = time.monotonic()
    base = reader.analyze_text(db, text, known_date=known_date)
    e = base.extracted
    categories = {c.name: c.id for c in db.execute(select(ComplaintCategory).where(ComplaintCategory.is_active)).scalars()}
    data: dict[str, Any] = {
        "subject": e.subject,
        "description": base.text,
        "summary": base.summary,
        "bus_number": e.bus_number,
        "incident_date": e.incident_date,
        "incident_time": e.incident_time,
        "incident_location": None,
        "vehicle_type": None,
        "origin": None,
        "destination": None,
        "fare_amount": _fare(e.fare),
        "category_id": base.category.category_id if base.category else None,
        "category_name": base.category.value if base.category else None,
        "severity_suggestion": None,  # filled below from the configurable rules; the officer always decides
        "severity_id": None,
        "priority_explanation": None,
        "priority_basis": None,
        "safety_warning": False,
        "category_explanation": None,
        "complaint_against": None,
        "reported_driver_name": None,
        "reported_conductor_name": None,
        "reported_owner_name": None,
        "ticket_number": None,
        "special_notes": None,
        "complainant_name": None,
        "contact_number": e.mobile,
        "email": e.email or header_email,
    }
    sources = {_ROW_FIELD.get(ev.field, ev.field): ev.quote for ev in base.evidence}
    pattern_values, pattern_quotes = _read_patterns(base.text)
    for field, value in pattern_values.items():
        data[field] = value
    sources.update(pattern_quotes)
    if data["complainant_name"] is None and header_name:  # the sender's display name on an email
        data["complainant_name"], sources["complainant_name"] = header_name, "Email sender"
    conflicts = list(base.conflicts)
    warnings: list[str] = []
    engine, model_version = reader.ENGINE, RULES_VERSION

    try:
        found, notes = llm_extractor.extract(base.text, sorted(categories))
        warnings += notes
        engine, model_version = settings.ai_chat_model, f"{settings.ai_chat_model}+{RULES_VERSION}"
        # The model fills what the patterns could not find; an exact pattern match is never replaced by its guess.
        for field in ("incident_location", "vehicle_type", "origin", "destination", "complaint_against", "complainant_name"):
            if data[field] is None:
                data[field] = getattr(found, field)
        for field, value in (("bus_number", found.bus_number), ("incident_date", found.incident_date), ("incident_time", found.incident_time), ("contact_number", found.contact_number), ("email", found.email)):
            if data[field] is None and value:
                data[field] = value
        if data["fare_amount"] is None and found.fare_amount:
            try:
                data["fare_amount"] = _fare(re.sub(r"[^\d.]", "", found.fare_amount))
            except ValueError:
                pass
        if found.subject:
            data["subject"] = found.subject
        if found.summary:
            data["summary"] = found.summary
        if found.category in categories:
            data["category_id"], data["category_name"] = categories[found.category], found.category
        conflicts += [c for c in found.conflicting_fields if c not in conflicts]
        for field, quote in found.evidence.items():
            if field in data and quote and llm_extractor.is_grounded(quote, base.text):
                sources.setdefault(field, quote)
    except llm_extractor.LlmUnavailable as exc:
        if settings.ai_extraction_enabled:  # it was meant to work, so the officer is told it did not
            warnings.append(f"The AI model could not be used ({exc}). The pattern reader was used instead.")

    _resolve_target(db, data)
    _verify_route(db, data, warnings)
    suggested = classification.suggest_priority(db, f"{data.get('subject') or ''} {base.text}", data.get("category_name"))
    if suggested:
        data["severity_suggestion"], data["severity_id"] = suggested["priority"], suggested["severity_id"]
        data["priority_explanation"], data["priority_basis"], data["safety_warning"] = (
            suggested["explanation"], ", ".join(suggested["basis"]), suggested["safety_warning"],
        )
    if data.get("category_name"):
        basis = base.category.basis if base.category and base.category.value == data["category_name"] else []
        data["category_explanation"] = (
            f"Suggested {data['category_name']}" + (f" because the text mentions: {', '.join(basis)}." if basis else " by the language model.")
        )
    data["special_notes"] = _special_notes(data)
    required = ["bus_number", "incident_date", "incident_time", "category_id", "complainant_name"]
    missing = [f for f in required if data[f] is None]
    if not (data["contact_number"] or data["email"]):
        missing.append("contact_number")
    return Reading(
        data,
        sources,
        missing,
        conflicts,
        warnings,
        engine,
        model_version,
        "completed" if not missing else "partial",
        LANGUAGE_CODE[base.language],
        int((time.monotonic() - started) * 1000),
    )


# ---------------------------------------------------------------- storing and reading back


def _add_extraction(db: Session, intake: ComplaintIntake, reading: Reading) -> ComplaintAiExtraction:
    version = (db.scalar(select(func.max(ComplaintAiExtraction.version)).where(ComplaintAiExtraction.intake_id == intake.id)) or 0) + 1
    row = ComplaintAiExtraction(
        intake_id=intake.id,
        version=version,
        extracted_data=reading.data,
        confidence_scores=None,
        source_references=[{"field": f, "quote": q} for f, q in reading.sources.items()],
        missing_fields=reading.missing,
        conflicting_fields=reading.conflicts,
        warnings=reading.warnings,
        engine=reading.engine,
        model_version=reading.model_version,
        status=reading.status,
        processing_time_ms=reading.ms,
    )
    db.add(row)
    intake.processing_status = reading.status
    intake.detected_language = reading.language
    db.flush()
    return row


def _mine(db: Session, user: Principal, intake_id: int) -> ComplaintIntake:
    intake = db.get(ComplaintIntake, intake_id)
    # Another officer's intake looks the same as one that does not exist.
    if intake is None or intake.created_by != user.id:
        raise ComplaintError(404, "intake_not_found", "That intake was not found.")
    return intake


def _out(db: Session, intake: ComplaintIntake) -> IntakeOut:
    ext = db.scalars(
        select(ComplaintAiExtraction).where(ComplaintAiExtraction.intake_id == intake.id).order_by(ComplaintAiExtraction.version.desc())
    ).first()
    assert ext is not None
    # The latest correction of each field, across every version of the reading.
    rows = db.execute(
        select(ComplaintAiFeedback)
        .join(ComplaintAiExtraction, ComplaintAiExtraction.id == ComplaintAiFeedback.extraction_id)
        .where(ComplaintAiExtraction.intake_id == intake.id)
        .order_by(ComplaintAiFeedback.id)
    ).scalars()
    corrections = {
        r.field_name: CorrectionOut(value=r.corrected_value, original=r.original_value, corrected_at=r.corrected_at.isoformat())
        for r in rows
    }
    return IntakeOut(
        intake_id=intake.id,
        source_type=intake.source_type,  # type: ignore[arg-type]
        processing_status=intake.processing_status,  # type: ignore[arg-type]
        detected_language=intake.detected_language,
        extraction_version=ext.version,
        extracted_data=ext.extracted_data,
        missing_fields=ext.missing_fields,
        conflicting_fields=ext.conflicting_fields,
        field_sources={r["field"]: r["quote"] for r in ext.source_references},
        confidence_scores=ext.confidence_scores,
        warnings=ext.warnings,
        engine=ext.engine,
        model_version=ext.model_version,
        original_text=intake.raw_text,
        source_meta=intake.source_meta,
        corrections=corrections,
        complaint_id=intake.complaint_id,
    )


def _check_medium(db: Session, medium_id: int | None) -> None:
    if medium_id is not None and db.get(ComplaintMedium, medium_id) is None:
        raise ComplaintError(422, "bad_medium", "That complaint medium does not exist.")


def create_text(db: Session, user: Principal, raw: str, medium_id: int | None) -> IntakeOut:
    _check_medium(db, medium_id)
    text = normalize(raw)
    if not text:
        raise ComplaintError(422, "empty_text", "There is no text to analyse.")
    reading = run_pipeline(db, text)  # a reader failure raises before anything is stored
    intake = ComplaintIntake(
        source_type="text",
        raw_text=raw,
        extracted_text=text,
        source_hash=hashlib.sha256(raw.encode("utf-8")).hexdigest(),
        medium_id=medium_id,
        created_by=user.id,
    )
    db.add(intake)
    db.flush()
    _add_extraction(db, intake, reading)
    audit_service.record(db, user, action="intake.analyze", entity_type="complaint_intake", entity_id=intake.id,
                         details={"source": "text", "engine": reading.engine, "status": reading.status})
    db.commit()
    return _out(db, intake)


def create_email(db: Session, user: Principal, raw: bytes, medium_id: int | None) -> IntakeOut:
    _check_medium(db, medium_id)
    parts = reader.parse_email(raw)
    digest = hashlib.sha256(raw).hexdigest()
    clash = db.scalar(
        select(ComplaintIntake.id).where(
            (ComplaintIntake.source_type == "email")
            & ((ComplaintIntake.source_hash == digest) | ((ComplaintIntake.source_message_id == parts["message_id"]) if parts["message_id"] else False))
        )
    )
    if clash is not None:
        raise ComplaintError(409, "duplicate_import", "This email has already been imported.")
    header_email = None
    if parts["sender"] and (m := re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", parts["sender"])):
        header_email = m.group(0)
    text = normalize(parts["body"])
    header_name = parseaddr(parts["sender"] or "")[0].strip() or None
    reading = run_pipeline(db, text, known_date=parts["received_date"], header_email=header_email, header_name=header_name)
    received = None
    if parts["received"]:
        try:
            received = datetime.fromisoformat(parts["received"])
        except ValueError:
            received = None  # an odd Date header is kept in source_meta only
    intake = ComplaintIntake(
        source_type="email",
        raw_text=raw.decode("utf-8", "replace"),
        extracted_text=text,
        source_hash=digest,
        source_message_id=parts["message_id"],
        source_meta={
            "sender": parts["sender"],
            "subject": parts["subject"],
            "date_header": parts["received"],
            "attachments": [a.model_dump() for a in parts["attachments"]],
        },
        medium_id=medium_id,
        received_at=received,
        created_by=user.id,
    )
    db.add(intake)
    try:
        db.flush()
    except IntegrityError:  # two imports of the same email at once: the second loses
        db.rollback()
        raise ComplaintError(409, "duplicate_import", "This email has already been imported.") from None
    _add_extraction(db, intake, reading)
    audit_service.record(db, user, action="intake.analyze", entity_type="complaint_intake", entity_id=intake.id,
                         details={"source": "email", "engine": reading.engine, "status": reading.status})
    db.commit()
    return _out(db, intake)


def get(db: Session, user: Principal, intake_id: int) -> IntakeOut:
    return _out(db, _mine(db, user, intake_id))


def reanalyze(db: Session, user: Principal, intake_id: int) -> IntakeOut:
    """A new version of the reading from the same original text. Earlier versions and corrections stay as they are."""
    intake = _mine(db, user, intake_id)
    if intake.complaint_id is not None:
        raise ComplaintError(409, "intake_locked", "This intake is already part of a complaint.")
    known = intake.received_at.date() if intake.received_at else None
    reading = run_pipeline(db, intake.extracted_text, known_date=known)
    row = _add_extraction(db, intake, reading)
    audit_service.record(db, user, action="intake.reanalyze", entity_type="complaint_intake", entity_id=intake.id,
                         details={"version": row.version, "engine": reading.engine})
    db.commit()
    return _out(db, intake)


def _check_value(db: Session, field: str, value: str | None) -> None:
    if value is None or value == "":
        return
    if field == "incident_date":
        try:
            if date.fromisoformat(value) > datetime.now(reader.LOCAL).date():
                raise ComplaintError(422, "bad_value", "The incident date cannot be in the future.")
        except ValueError:
            raise ComplaintError(422, "bad_value", "The incident date must be yyyy-mm-dd.") from None
    elif field == "incident_time" and not _TIME.match(value):
        raise ComplaintError(422, "bad_value", "The incident time must be HH:MM.")
    elif field == "severity_id":
        if not value.isdigit() or db.scalar(select(Severity.id).where(Severity.id == int(value))) is None:
            raise ComplaintError(422, "bad_severity", "That is not one of the priority levels.")
    elif field == "category_id":
        if not value.isdigit() or db.scalar(select(ComplaintCategory.id).where(ComplaintCategory.id == int(value), ComplaintCategory.is_active)) is None:
            raise ComplaintError(422, "bad_category", "That is not an official complaint category.")


def add_feedback(db: Session, user: Principal, intake_id: int, body: FeedbackBody) -> IntakeOut:
    """Records the officer's changes to the latest reading, one row per changed field."""
    intake = _mine(db, user, intake_id)
    ext = db.scalars(
        select(ComplaintAiExtraction).where(ComplaintAiExtraction.intake_id == intake.id).order_by(ComplaintAiExtraction.version.desc())
    ).first()
    assert ext is not None
    changed: dict[str, dict[str, Any]] = {}
    for item in body.corrections:
        value = item.value.strip() if item.value else None
        value = value or None
        _check_value(db, item.field, value)
        original = ext.extracted_data.get(item.field)
        original_text = None if original is None else str(original)
        if value == original_text:
            continue  # not a change
        db.add(
            ComplaintAiFeedback(
                extraction_id=ext.id,
                field_name=item.field,
                original_value=original_text,
                corrected_value=value,
                reason=item.reason,
                model_version=ext.model_version,
                corrected_by=user.id,
            )
        )
        changed[item.field] = {"from": original_text, "to": value}
    if changed:
        audit_service.record(db, user, action="intake.correct", entity_type="complaint_intake", entity_id=intake.id,
                             details={"extraction_id": ext.id, "changes": changed})
        db.commit()
    return _out(db, intake)


def link_to_complaint(db: Session, user: Principal, intake_id: int, complaint_id: int) -> IntakeOut:
    """Ties a stored intake to the complaint the officer made from it. Only the officer's own intake, and only a
    complaint that can still be changed. Linking again to the same complaint changes nothing."""
    from app.models import Complaint
    from app.services.complaint_intake_service import EDITABLE

    intake = _mine(db, user, intake_id)
    complaint = db.get(Complaint, complaint_id)
    if complaint is None:
        raise ComplaintError(404, "not_found", "That complaint does not exist.")
    if intake.complaint_id == complaint.id:
        return _out(db, intake)
    if intake.complaint_id is not None:
        raise ComplaintError(409, "already_linked", "This intake belongs to another complaint.")
    if complaint.status not in EDITABLE:
        raise ComplaintError(409, "not_editable", "This complaint can no longer be changed.")
    intake.complaint_id = complaint.id
    audit_service.record(db, user, action="intake.link", entity_type="complaint_intake", entity_id=intake.id,
                         complaint_id=complaint.id, details={"complaint_id": complaint.id})
    db.commit()
    return _out(db, intake)


def for_complaint(db: Session, user: Principal, complaint_id: int) -> list[IntakeOut]:
    """The officer's own stored intakes for a complaint, newest first, so a resumed draft gets its source back."""
    ids = db.scalars(
        select(ComplaintIntake.id)
        .where(ComplaintIntake.complaint_id == complaint_id, ComplaintIntake.created_by == user.id)
        .order_by(ComplaintIntake.id.desc())
    ).all()
    return [_out(db, db.get(ComplaintIntake, i)) for i in ids]  # type: ignore[arg-type]
