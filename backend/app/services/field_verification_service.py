"""A verification status for each field of a complaint, from the records and plain validation rules.

    verified   green   Database verified: the value matches the registered records (bus, route, district)
    extracted  blue    Successfully extracted or entered, and valid, but nothing in the records confirms it
    review     yellow  Manual review required: present but uncertain, partial or not in the records
    invalid    red     Invalid or conflicting: a bad format, a future date, a wrong district
    missing    gray    Information not available

There are no confidence percentages: nothing here is calibrated, so none is invented. Bus, route and district always come
from the registered records (route_resolution_service), never from the text. People named in a complaint are never
attributed from a name alone.
"""

from datetime import date, datetime, time
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.identifiers import normalise_identifier
from app.core.enums import PersonType
from app.core.timezone import LOCAL
from app.models import Area, ComplaintCategory, Person, Severity
from app.schemas.l1_complaints import FieldCheck
from app.services import route_resolution_service as route_resolution

FIELDS = (
    ("complainant_name", "Complainant name"),
    ("mobile", "Telephone number"),
    ("email", "Email address"),
    ("bus_number", "Bus registration number"),
    ("incident_date", "Incident date"),
    ("incident_location", "Incident location"),
    ("route", "Bus route"),
    ("district", "Responsible district"),
    ("category", "Complaint category"),
    ("priority", "Complaint priority"),
    ("description", "Complaint description"),
    ("driver_name", "Driver name"),
    ("conductor_name", "Conductor name"),
)
MIN_DESCRIPTION = 20


def _c(status: str, label: str, message: str) -> FieldCheck:
    return FieldCheck(status=status, label=label, message=message)  # type: ignore[arg-type]


def _clean(value: Any) -> str:
    return " ".join(str(value).split()) if value not in (None, "") else ""


def _person_note(db: Session, name: str, kind: PersonType, label: str) -> FieldCheck:
    if not name:
        return _c("missing", label, "Not mentioned in the complaint.")
    matches = db.scalars(select(Person).where(Person.person_type == kind, Person.is_active, func.lower(Person.full_name) == name.lower()).limit(3)).all()
    if matches:
        return _c(
            "review", label,
            f"A registered {kind.value} has this name. A name alone does not show who was on duty, so nobody is linked; check before choosing a person.",
        )
    return _c("extracted", label, "Kept as reported. No registered person is linked.")


def verify(db: Session, f: dict[str, Any]) -> dict[str, FieldCheck]:
    """`f` holds the values as they are now: anonymous, name, mobile, email, vehicle_number, incident_date, incident_time,
    incident_location, route_stand_id, area_id, category_id, severity_id, description, driver_name, conductor_name."""
    out: dict[str, FieldCheck] = {}
    names = dict(FIELDS)

    # complainant ------------------------------------------------------------------
    name = _clean(f.get("name"))
    if f.get("anonymous"):
        out["complainant_name"] = _c("extracted", names["complainant_name"], "Anonymous complaint: no name is kept.")
    elif name:
        out["complainant_name"] = _c("extracted", names["complainant_name"], "Entered; it is not checked against any record.")
    else:
        out["complainant_name"] = _c("missing", names["complainant_name"], "Needed unless the complaint is anonymous.")

    mobile = _clean(f.get("mobile"))
    if not mobile:
        out["mobile"] = _c("missing", names["mobile"], "Optional; a message can only be sent when a contact is recorded.")
    else:
        parsed = normalise_identifier(mobile)
        out["mobile"] = (
            _c("extracted", names["mobile"], f"Valid Sri Lankan mobile number ({parsed[1]}).")
            if parsed and parsed[0] == "phone"
            else _c("invalid", names["mobile"], "This is not a valid Sri Lankan mobile number.")
        )
    email = _clean(f.get("email"))
    if not email:
        out["email"] = _c("missing", names["email"], "Optional.")
    else:
        parsed = normalise_identifier(email)
        out["email"] = (
            _c("extracted", names["email"], "Valid email address format.")
            if parsed and parsed[0] == "email"
            else _c("invalid", names["email"], "This is not a valid email address.")
        )

    # date -------------------------------------------------------------------------
    raw_date = _clean(f.get("incident_date"))
    on: date | None = None
    if not raw_date:
        out["incident_date"] = _c("missing", names["incident_date"], "Required.")
    else:
        try:
            on = date.fromisoformat(raw_date)
        except ValueError:
            out["incident_date"] = _c("invalid", names["incident_date"], "This is not a valid date.")
        else:
            if on > datetime.now(LOCAL).date():
                out["incident_date"] = _c("invalid", names["incident_date"], "The incident date cannot be in the future.")
                on = None
            else:
                out["incident_date"] = _c("extracted", names["incident_date"], "A valid date that is not in the future.")

    # bus, route, district: from the records only -----------------------------------
    number = _clean(f.get("vehicle_number"))
    route_id = f.get("route_stand_id")
    found = route_resolution.resolve(db, number, on, route_id) if number else None
    if not number:
        for key in ("bus_number", "route", "district"):
            out[key] = _c("missing", names[key], "Needs the bus registration number." if key != "bus_number" else "Required.")
    else:
        normal = route_resolution.normalize_number(number)
        if found.status == "invalid_number":
            out["bus_number"] = _c("invalid", names["bus_number"], found.message)
        elif found.status == "vehicle_not_found":
            out["bus_number"] = _c("review", names["bus_number"], f"{normal} is not on record. Check the number; it is kept as reported and unverified.")
        else:
            out["bus_number"] = _c("verified", names["bus_number"], f"Registered bus {found.vehicle_number}.")
        if found.status in ("invalid_number", "vehicle_not_found"):
            out["route"] = _c("missing", names["route"], "No registered bus, so no registered route.")
            out["district"] = (
                _c("review", names["district"], "Chosen by the officer; there is no record to check it against.")
                if f.get("area_id")
                else _c("missing", names["district"], "Choose the responsible district.")
            )
        else:
            if found.route is not None:
                out["route"] = _c("verified", names["route"], f"Registered route: {found.route.route_name}.")
            elif found.status == "multiple_routes":
                out["route"] = _c("review", names["route"], "More than one registered route; choose the one for this incident.")
            else:
                out["route"] = _c("review", names["route"], found.message)
            area = f.get("area_id")
            if found.area_id is not None and area not in (None, found.area_id):
                out["district"] = _c("invalid", names["district"], f"Wrong district. According to the registered bus route, the correct district is {found.area_name}.")
            elif found.area_id is not None:
                out["district"] = _c("verified", names["district"], f"{found.area_name}, from the registered route.")
            else:
                out["district"] = _c("review", names["district"], found.message)

    # place, category, priority, description ------------------------------------------
    place = _clean(f.get("incident_location"))
    out["incident_location"] = (
        _c("extracted", names["incident_location"], "Kept as written; places are not checked against a map.")
        if place else _c("missing", names["incident_location"], "Not stated.")
    )
    category = f.get("category_id")
    if category is None:
        out["category"] = _c("missing", names["category"], "Choose the category.")
    else:
        row = db.scalar(select(ComplaintCategory.name).where(ComplaintCategory.id == category, ComplaintCategory.is_active))
        out["category"] = (
            _c("review", names["category"], f"{row}: suggested, not confirmed until you check it.")
            if f.get("category_suggested") and row else
            _c("verified", names["category"], f"{row}: an official category.") if row else
            _c("invalid", names["category"], "Not an official category.")
        )
    severity = f.get("severity_id")
    if severity is None:
        out["priority"] = _c("missing", names["priority"], "Choose the priority.")
    else:
        row = db.scalar(select(Severity.name).where(Severity.id == severity))
        out["priority"] = (
            _c("review", names["priority"], f"{row}: suggested by rules, not an official decision.")
            if f.get("priority_suggested") and row else
            _c("verified", names["priority"], f"{row}: chosen by the officer.") if row else
            _c("invalid", names["priority"], "Not a priority level.")
        )
    text = _clean(f.get("description"))
    out["description"] = (
        _c("missing", names["description"], "Required.") if not text else
        _c("review", names["description"], "Very short; add what happened if you can.") if len(text) < MIN_DESCRIPTION else
        _c("extracted", names["description"], "Entered.")
    )

    out["driver_name"] = _person_note(db, _clean(f.get("driver_name")), PersonType.DRIVER, names["driver_name"])
    out["conductor_name"] = _person_note(db, _clean(f.get("conductor_name")), PersonType.CONDUCTOR, names["conductor_name"])
    return {key: out[key] for key, _ in FIELDS}
