"""DEVELOPMENT ONLY: synthetic complaints for the simplified Level 1 workflow, from a start date up to today.

    python -m app.scripts.seed_complaint_fixtures                          dry run: what would be created (changes nothing)
    python -m app.scripts.seed_complaint_fixtures --confirm                create it
    python -m app.scripts.seed_complaint_fixtures --count 200 --seed 7 --start 2026-03-01 --confirm

Every record is synthetic and marked so: it belongs to a `synthetic_batches` row, its client_request_id starts with
"fixture-" and its subject starts with "[SYNTHETIC]". Names are fictional, phone numbers are 0700xxxxxx and e-mail
addresses end in .invalid. No daily trips, duty snapshots, audit rows or people records are created, and no existing row
is changed. A bus is one of the vehicles already in the database or, for a share of the complaints, a made-up number that
is on no record (SYN-nnnn), which is how a bus that is not on record is registered.

The same seed gives the same complaints. A second run finds the rows it made (by client_request_id) and adds nothing; a
larger --count adds only the new ones. Incident dates are never after today, and a complaint is never received before
its incident date. It refuses to run unless APP_ENV=development and the database is on this computer.

It also adds the PROPOSED complaint types and categories (see TAXONOMY) when they are missing, and links each category to
its types. That taxonomy is a proposal, not an approved SPRPTA classification: run this against a development database
only, never against shared master data that Admin maintains.
"""

import argparse
import random
from collections import Counter
from datetime import date, datetime, time, timedelta
from urllib.parse import urlparse

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.enums import ComplaintStatus, RejectionType
from app.core.roles import UserRole
from app.core.timezone import LOCAL
from app.db.session import SessionLocal
from app.models import (
    Area,
    Complaint,
    ComplaintCategory,
    ComplaintCategoryTarget,
    ComplaintMedium,
    ComplaintTargetType,
    Severity,
    SyntheticBatch,
    User,
    Vehicle,
)
from app.scripts.seed_dev_complaints import check_environment

MARKER = "[SYNTHETIC]"
REQUEST_PREFIX = "fixture-"
DEFAULT_START = date(2026, 1, 1)

# group -> complaint target codes it belongs to, and its categories with a short incident phrase in English, Singlish,
# Sinhala and Tamil. Proposed taxonomy only.
TAXONOMY: dict[str, tuple[tuple[str, ...], list[tuple[str, tuple[str, str, str, str]]]]] = {
    "Driver Related": (("driver",), [
        ("Reckless Driving", ("the driver drove recklessly", "driver bus eka hari ugra widihata wahuwa", "රියදුරු අවදානම් ලෙස බස් රථය පැදවීය", "ஓட்டுநர் ஆபத்தான முறையில் ஓட்டினார்")),
        ("Dangerous Driving", ("the driver drove in a dangerous way near the junction", "driver danger widihata bus eka wetuna", "රියදුරු භයානක ලෙස රිය පැදවීය", "ஓட்டுநர் அபாயகரமாக ஓட்டினார்")),
        ("Speeding", ("the bus was speeding on the main road", "bus eka hari wegayen yanawa", "බස් රථය අධික වේගයෙන් ධාවනය විය", "பேருந்து அதிக வேகத்தில் சென்றது")),
        ("Driver Misconduct", ("the driver was rude to passengers", "driver passengers ta rude una", "රියදුරු මගීන් සමඟ රළු ලෙස හැසිරුණා", "ஓட்டுநர் பயணிகளிடம் முரட்டுத்தனமாக நடந்தார்")),
        ("Unsafe Overtaking", ("the driver overtook unsafely on a curve", "driver curve ekedi unsafe overtake kala", "රියදුරු වංගුවේදී අනාරක්ෂිත ලෙස ඉදිරියට ගියා", "ஓட்டுநர் வளைவில் ஆபத்தாக முந்திச் சென்றார்")),
        ("Failure to Stop", ("the bus did not stop at the bus stand", "bus eka bus stand eke nawaththuwe na", "බස් රථය නැවතුම්පොළේ නතර කළේ නැහැ", "பேருந்து நிறுத்தத்தில் நிற்கவில்லை")),
    ]),
    "Conductor Related": (("conductor",), [
        ("Failure to Issue Ticket", ("the conductor did not issue a ticket", "conductor ticket eka dunne na", "කොන්දොස්තර ටිකට් පත දුන්නේ නැහැ", "நடத்துனர் பயணச்சீட்டு வழங்கவில்லை")),
        ("Overcharging", ("the conductor charged more than the correct fare", "conductor adu fare ekata wada gaththa", "කොන්දොස්තර නියමිත ගාස්තුවට වඩා අය කළා", "நடத்துனர் சரியான கட்டணத்தை விட அதிகம் வசூலித்தார்")),
        ("Incorrect Fare", ("the fare charged did not match the fare chart", "fare eka chart ekata match una na", "අය කළ ගාස්තුව ගාස්තු වගුවට නොගැලපුණා", "வசூலித்த கட்டணம் கட்டண அட்டவணையுடன் பொருந்தவில்லை")),
        ("Conductor Misconduct", ("the conductor spoke rudely to passengers", "conductor passengers ta rude widihata katha kala", "කොන්දොස්තර මගීන්ට රළු ලෙස කතා කළා", "நடத்துனர் பயணிகளிடம் கடுமையாகப் பேசினார்")),
        ("Refusal to Provide Change", ("the conductor refused to return the balance", "conductor balance eka dunne na", "කොන්දොස්තර ඉතිරි මුදල ආපසු දුන්නේ නැහැ", "நடத்துனர் மீதிப் பணத்தைத் தரவில்லை")),
        ("Passenger Harassment", ("the conductor harassed a passenger", "conductor passenger kenek hingimata kala", "කොන්දොස්තර මගියෙකුට හිරිහැර කළා", "நடத்துனர் ஒரு பயணிக்குத் தொல்லை கொடுத்தார்")),
    ]),
    "Bus Related": (("owner", "bus_service"), [
        ("Poor Vehicle Condition", ("the bus was in poor condition", "bus eka hari kadala thibuna", "බස් රථය නරක තත්ත්වයේ තිබුණා", "பேருந்து மோசமான நிலையில் இருந்தது")),
        ("Overcrowding", ("the bus was dangerously overcrowded", "bus eka hari ganak yanna thibuna", "බස් රථය අධික ජනාකීර්ණව තිබුණා", "பேருந்தில் அதிக கூட்டம் இருந்தது")),
        ("Cleanliness Issues", ("the bus was very dirty", "bus eka hari kasala", "බස් රථය ඉතා අපිරිසිදුයි", "பேருந்து மிகவும் அசுத்தமாக இருந்தது")),
        ("Unsafe Vehicle Condition", ("the doors and brakes seemed unsafe", "door saha brake unsafe wage", "දොරවල් සහ තිරිංග අනාරක්ෂිත ලෙස පෙනුණා", "கதவுகளும் பிரேக்குகளும் பாதுகாப்பற்றதாகத் தெரிந்தன")),
        ("Accessibility Issues", ("an elderly passenger could not board easily", "wayasa passenger kenekta bus eka ganna bari una", "වයෝවෘද්ධ මගියෙකුට ගොඩවීමට අපහසු වුණා", "முதிய பயணி ஏறுவதற்குச் சிரமப்பட்டார்")),
    ]),
    "Service Related": (("bus_service",), [
        ("Bus Delays", ("the bus was more than an hour late", "bus eka pahak wadi velawak late una", "බස් රථය පැයකට වඩා ප්‍රමාද වුණා", "பேருந்து ஒரு மணி நேரத்துக்கு மேல் தாமதமானது")),
        ("Failure to Operate", ("the scheduled bus did not operate", "time table eke bus eka aawe na", "නියමිත බස් රථය ධාවනය වුණේ නැහැ", "திட்டமிட்ட பேருந்து இயங்கவில்லை")),
        ("Early Departure", ("the bus left earlier than the scheduled time", "bus eka kalin gihin", "බස් රථය නියමිත වේලාවට පෙර පිටත් වුණා", "பேருந்து நேரத்துக்கு முன்பே புறப்பட்டது")),
        ("Unauthorized Route Change", ("the bus took a different route", "bus eka wenama maga gihin", "බස් රථය වෙනත් මාර්ගයක ගියා", "பேருந்து வேறு வழியில் சென்றது")),
        ("Irregular Service", ("the service on this route is irregular", "me route eke service eka irregular", "මෙම මාර්ගයේ සේවාව අක්‍රමවත්", "இந்த வழித்தடத்தில் சேவை ஒழுங்கற்றது")),
        ("Unauthorized Stops", ("the bus stopped at unauthorised places", "bus eka anawashya thanwala nawaththuwa", "බස් රථය අනවසර ස්ථානවල නැවැත්වුවා", "பேருந்து அங்கீகரிக்கப்படாத இடங்களில் நின்றது")),
    ]),
    "Other": (("other",), [
        ("General Complaint", ("I want to report a general problem with this service", "me service eke podi prashnayak report karanna", "මෙම සේවාව පිළිබඳ සාමාන්‍ය පැමිණිල්ලක්", "இந்த சேவை பற்றிய பொதுவான புகார்")),
        ("Other Transport-Related Complaint", ("there was another transport-related problem", "wena transport prashnayak thibuna", "වෙනත් ප්‍රවාහන ගැටලුවක් තිබුණා", "வேறொரு போக்குவரத்துப் பிரச்சினை இருந்தது")),
    ]),
}

FRAMES = (  # English, Singlish, Sinhala, Tamil
    "On {d}, on bus {bus}, {p}.{extra}",
    "{d} dina {bus} bus eke {p}.{extra}",
    "{d} දින {bus} බස් රථයේදී {p}.{extra}",
    "{d} அன்று {bus} பேருந்தில் {p}.{extra}",
)
LANGUAGES = ("English", "Singlish", "Sinhala", "Tamil")
LANGUAGE_WEIGHTS = (45, 20, 25, 10)
STATUSES = ("forwarded", "rejected", "draft", "incomplete")
STATUS_WEIGHTS = (62, 14, 12, 12)
REJECTIONS = (
    (RejectionType.INVALID, "The complaint did not describe an incident that can be acted on."),
    (RejectionType.SPAM, "The message was not a genuine complaint."),
    (RejectionType.OUT_OF_JURISDICTION, "The service is not regulated by this authority."),
)
FIRST = ("Nimal", "Kamal", "Sunil", "Anura", "Kumari", "Sanduni", "Dilani", "Ruwan", "Tharindu", "Nadeesha", "Arun", "Priya", "Selvam", "Mala")
LAST = ("Perera", "Silva", "Fernando", "Jayasinghe", "Wijesekara", "Rajapaksha", "Kumar", "Selvarajah", "Bandara", "Gunawardena")
CREW = ("Sampath", "Lasantha", "Mahesh", "Kasun", "Pradeep", "Rohan", "Janaka")
PLACES = ("Galle", "Matara", "Akuressa", "Hambantota", "Weligama", "Elpitiya", "Tangalle", "Ambalangoda")


def build_context(db: Session) -> dict:
    """The master data a fixture draws on. Fails clearly when the development database is not set up."""
    mediums = list(db.scalars(select(ComplaintMedium).where(ComplaintMedium.is_active, ComplaintMedium.is_system.is_(False)).order_by(ComplaintMedium.id)))
    severities = list(db.scalars(select(Severity).where(Severity.is_active).order_by(Severity.rank)))
    officer = db.scalar(select(User).where(User.role == UserRole.L1, User.is_active).order_by(User.id))
    l2_by_area = {u.area_id: u for u in db.scalars(select(User).where(User.role == UserRole.L2, User.is_active, User.area_id.is_not(None)))}
    vehicles = list(db.scalars(select(Vehicle).where(Vehicle.registered_area_id.in_(list(l2_by_area) or [0])).order_by(Vehicle.id).limit(200)))
    targets = {t.code: t for t in db.scalars(select(ComplaintTargetType))}
    areas = list(db.scalars(select(Area).where(Area.id.in_(list(l2_by_area) or [0])).order_by(Area.id)))
    if not (mediums and severities and officer and l2_by_area and targets and areas):
        raise SystemExit("The development database is not set up (mediums, severities, a Level 1 account, area officers). Run `python -m app.scripts.seed` first.")
    return {"mediums": mediums, "severities": severities, "officer": officer, "l2": l2_by_area, "vehicles": vehicles, "targets": targets, "areas": areas}


def ensure_taxonomy(db: Session, targets: dict[str, ComplaintTargetType]) -> dict[str, list[tuple[ComplaintCategory, tuple[str, str, str, str]]]]:
    """The proposed categories, created when missing, each linked to the types it belongs to. Returns them by group."""
    result: dict[str, list[tuple[ComplaintCategory, tuple[str, str, str, str]]]] = {}
    for group, (codes, categories) in TAXONOMY.items():
        result[group] = []
        for name, phrases in categories:
            row = db.scalar(select(ComplaintCategory).where(ComplaintCategory.name == name))
            if row is None:
                row = ComplaintCategory(name=name, description="Proposed category (development fixture)")
                db.add(row)
                db.flush()
            for code in codes:
                if code in targets and db.get(ComplaintCategoryTarget, (row.id, targets[code].id)) is None:
                    db.add(ComplaintCategoryTarget(category_id=row.id, target_type_id=targets[code].id))
            result[group].append((row, phrases))
    db.flush()
    return result


def _when(day: date, rng: random.Random, floor: datetime | None = None) -> datetime:
    value = datetime.combine(day, time(rng.randint(6, 21), rng.randint(0, 59)), tzinfo=LOCAL)
    return max(value, floor) if floor else value


def fixture(i: int, seed: int, start: date, end: date, ctx: dict, taxonomy: dict, batch: SyntheticBatch, now: datetime) -> Complaint:
    """Complaint number i. Everything comes from a generator seeded by (seed, i), so it never depends on other rows."""
    rng = random.Random(f"{seed}-{i}")
    group = rng.choices(list(TAXONOMY), weights=(22, 30, 14, 24, 10))[0]
    category, phrases = rng.choice(taxonomy[group])
    codes = TAXONOMY[group][0]
    target = ctx["targets"].get(rng.choice(codes)) or next(iter(ctx["targets"].values()))
    lang = rng.choices(range(4), weights=LANGUAGE_WEIGHTS)[0]
    status = ComplaintStatus(rng.choices(STATUSES, weights=STATUS_WEIGHTS)[0])

    incident = start + timedelta(days=rng.randint(0, (end - start).days))
    received = _when(min(incident + timedelta(days=rng.choice((0, 0, 0, 1, 1, 2, 3, 5))), end), rng)
    received = min(max(received, _when(incident, rng, None)), now)

    known = bool(ctx["vehicles"]) and rng.random() < 0.85
    vehicle = rng.choice(ctx["vehicles"]) if known else None
    number = vehicle.vehicle_number if vehicle else f"SYN-{rng.randint(1000, 9999)}"
    area = vehicle.registered_area_id if vehicle else rng.choice(ctx["areas"]).id
    l2 = ctx["l2"].get(area)
    if status == ComplaintStatus.FORWARDED and l2 is None:
        status = ComplaintStatus.INCOMPLETE

    extra, notes = "", None
    detail: dict = {}
    if rng.random() < 0.55:  # optional details, present in about half
        crew = rng.choice(CREW)
        if "conductor" in codes:
            detail["reported_conductor_name"] = crew
        elif "driver" in codes:
            detail["reported_driver_name"] = crew
        origin, destination = rng.sample(PLACES, 2)
        detail.update(reported_origin=origin, reported_destination=destination, reported_route_number=f"{rng.randint(1, 99)}/{rng.randint(1, 4)}")
        if group == "Conductor Related":
            detail["reported_fare"] = rng.choice((50, 80, 120, 150, 200, 250))
            if category.name == "Failure to Issue Ticket":
                detail["ticket_number"] = None
        notes = f"Reported journey from {origin} to {destination}."
        extra = f" {origin} - {destination}."
    first, last = rng.choice(FIRST), rng.choice(LAST)
    anonymous = rng.random() < 0.08
    complaint = Complaint(
        status=status,
        client_request_id=f"{REQUEST_PREFIX}{seed}-{i}",
        synthetic_batch_id=batch.id,
        entered_by_user_id=ctx["officer"].id,
        medium_id=rng.choice(ctx["mediums"]).id,
        is_anonymous=anonymous,
        complainant_name=None if anonymous else f"{first} {last} (synthetic)",
        contact_phone=None if anonymous else f"0700{i % 1_000_000:06d}",
        contact_email=None if anonymous or rng.random() < 0.5 else f"synthetic{i}@example.invalid",
        complaint_date=incident,
        incident_time=time(rng.randint(5, 21), rng.choice((0, 15, 30, 45))) if rng.random() < 0.6 else None,
        incident_location=rng.choice(PLACES) + " bus stand" if rng.random() < 0.4 else None,
        target_type_id=target.id,
        complainant_type="passenger",
        category_id=category.id,
        severity_id=rng.choices(ctx["severities"], weights=(2, 4, 8, 6)[: len(ctx["severities"])] or None)[0].id,
        subject=f"{MARKER} {category.name} on {number}",
        description=f"{MARKER} " + FRAMES[lang].format(d=incident.isoformat(), bus=number, p=phrases[lang], extra=extra),
        vehicle_number_entered=number,
        vehicle_id=vehicle.id if vehicle else None,
        bus_verification="unverified" if vehicle else "not_found",
        area_id=area,
        special_notes=notes,
        created_at=received,
        updated_at=received,
        **{k: v for k, v in detail.items() if v is not None},
    )
    if status != ComplaintStatus.DRAFT:
        complaint.registered_at = received
    if status == ComplaintStatus.INCOMPLETE:
        complaint.paused_since = received
        gap = rng.choice(("severity_id", "complainant_name", "category_id", "description"))  # genuinely missing
        if gap == "complainant_name" and not anonymous:
            complaint.complainant_name = None
        elif gap == "severity_id":
            complaint.severity_id = None
        elif gap == "category_id":
            complaint.category_id = None
        else:
            complaint.description = None
    elif status == ComplaintStatus.FORWARDED:
        complaint.forwarded_at = min(received + timedelta(hours=rng.randint(1, 60)), now)
        complaint.assigned_l2_user_id = l2.id
        complaint.updated_at = complaint.forwarded_at
    elif status == ComplaintStatus.REJECTED:
        kind, reason = rng.choice(REJECTIONS)
        complaint.rejection_type, complaint.rejection_reason = kind, f"{MARKER} {reason}"
        complaint.rejected_at = min(received + timedelta(hours=rng.randint(1, 72)), now)
        complaint.updated_at = complaint.rejected_at
    elif status == ComplaintStatus.DRAFT:
        for field in rng.sample(("severity_id", "description", "contact_phone", "incident_time"), 2):
            setattr(complaint, field, None)
    return complaint


def run(db: Session, count: int, seed: int, start: date, end: date, confirm: bool) -> dict:
    ctx = build_context(db)
    today = datetime.now(LOCAL).date()
    if end > today:
        raise SystemExit(f"--end {end} is in the future; the latest allowed is today ({today}).")
    if start > end:
        raise SystemExit("--start is after --end.")
    existing = set(db.scalars(select(Complaint.client_request_id).where(Complaint.client_request_id.like(f"{REQUEST_PREFIX}{seed}-%"))))
    todo = [i for i in range(count) if f"{REQUEST_PREFIX}{seed}-{i}" not in existing]
    summary = {"existing": len(existing), "new": len(todo)}
    if not confirm:
        return summary
    taxonomy = ensure_taxonomy(db, ctx["targets"])
    name = f"complaint-fixtures-{seed}"
    batch = db.scalar(select(SyntheticBatch).where(SyntheticBatch.name == name))
    if batch is None:
        batch = SyntheticBatch(
            name=name, scale=f"{count} complaints", seed=seed,
            config={"kind": "complaint-fixtures", "start": start.isoformat(), "end": end.isoformat(), "count": count},
            note="Synthetic development complaints for the simplified Level 1 workflow. Not real cases.",
        )
        db.add(batch)
        db.flush()
    now = datetime.now(LOCAL)
    made = []
    for i in todo:
        complaint = fixture(i, seed, start, end, ctx, taxonomy, batch, now)
        needs_reference = complaint.status not in (ComplaintStatus.DRAFT, ComplaintStatus.REJECTED)
        if needs_reference:
            complaint.reference_number = f"TEMP-{REQUEST_PREFIX}{seed}-{i}"  # the table requires one at insert time
        db.add(complaint)
        made.append((complaint, needs_reference))
    db.flush()
    for complaint, needs_reference in made:
        if needs_reference:
            complaint.reference_number = f"SPRPTA-{complaint.created_at.astimezone(LOCAL).year}-{complaint.id:06d}"
    db.commit()
    return summary


def describe(db: Session, seed: int) -> None:
    rows = db.execute(
        select(Complaint.status, Complaint.complaint_date, ComplaintCategory.name)
        .join(ComplaintCategory, ComplaintCategory.id == Complaint.category_id, isouter=True)
        .where(Complaint.client_request_id.like(f"{REQUEST_PREFIX}{seed}-%"))
    ).all()
    if not rows:
        return
    dates = [r.complaint_date for r in rows]
    print(f"Fixtures in the database: {len(rows)}; incident dates {min(dates)} to {max(dates)}")
    print("  by status:", ", ".join(f"{k.value} {v}" for k, v in sorted(Counter(r.status for r in rows).items(), key=lambda kv: kv[0].value)))
    months = Counter(d.strftime("%Y-%m") for d in dates)
    print("  by month:", ", ".join(f"{k} {v}" for k, v in sorted(months.items())))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--count", type=int, default=500)
    parser.add_argument("--seed", type=int, default=2026)
    parser.add_argument("--start", type=date.fromisoformat, default=DEFAULT_START)
    parser.add_argument("--end", type=date.fromisoformat, default=None, help="default: today")
    parser.add_argument("--confirm", action="store_true", help="really write to the database (without it nothing changes)")
    args = parser.parse_args()
    check_environment()
    end = args.end or datetime.now(LOCAL).date()
    print(f"Database: {urlparse(settings.database_url.replace('+psycopg', '')).path.lstrip('/')} (development)")
    print(f"Plan: {args.count} complaints, seed {args.seed}, incident dates {args.start} to {end}\n")
    with SessionLocal() as db:
        summary = run(db, args.count, args.seed, args.start, end, args.confirm)
        print(f"Already there: {summary['existing']}; {'created' if args.confirm else 'would create'}: {summary['new']}")
        if args.confirm:
            describe(db, args.seed)
        else:
            print("\nNothing was written. Add --confirm to create it.")


if __name__ == "__main__":
    main()
