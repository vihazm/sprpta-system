"""DEVELOPMENT ONLY: add sample complaints in bulk, and report what the database holds.

    python -m app.scripts.test_data report                  counts of what is in the database (changes nothing)
    python -m app.scripts.test_data add --count 500         what would be added (changes nothing)
    python -m app.scripts.test_data add --count 500 --confirm    add them

It only ever adds. It uses the buses, categories, severities and mediums already there, so there are no unknown
buses or new categories, and it writes no decision, rating or performance data. Every complaint it makes belongs
to the synthetic batch "extra-test-data" (so the app marks it as simulated) and has no contact details, so no
message can go to anyone. For simulated daily records as well, use `python -m app.synthetic`.
"""

import argparse
import random
from datetime import datetime, timedelta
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
    ComplaintMedium,
    DailyTrip,
    Person,
    Severity,
    SyntheticBatch,
    User,
    Vehicle,
)
from app.scripts.seed_dev_complaints import check_environment

BATCH = "extra-test-data"
MARKER = "[TEST]"
MAX_COUNT = 20_000
# How the statuses are shared out, in percent.
STATUSES = {
    ComplaintStatus.FORWARDED: 60,
    ComplaintStatus.DRAFT: 15,
    ComplaintStatus.INCOMPLETE: 15,
    ComplaintStatus.REJECTED: 10,
}
SUBJECTS = (
    "Bus did not stop at the stand",
    "Charged more than the fare",
    "Rude to a passenger",
    "Driving too fast",
    "Bus left before time",
    "No ticket was given",
    "Bus was overcrowded",
)


def _batch(db: Session) -> SyntheticBatch:
    batch = db.scalar(select(SyntheticBatch).where(SyntheticBatch.name == BATCH))
    if batch is None:
        batch = SyntheticBatch(name=BATCH, scale="extra", seed=0, config={})
        db.add(batch)
        db.flush()
    return batch


def add(db: Session, count: int, *, seed: int | None = None) -> int:
    """Add `count` sample complaints in one transaction. Nothing that is already there is changed."""
    check_environment()
    if not 1 <= count <= MAX_COUNT:
        raise SystemExit(f"--count must be between 1 and {MAX_COUNT}.")
    officer = db.scalar(select(User).where(User.role == UserRole.L1, User.is_active).order_by(User.id))
    area_officers = dict(db.execute(select(User.area_id, User.id).where(User.role == UserRole.L2, User.is_active)).all())
    vehicles = list(db.scalars(select(Vehicle).where(Vehicle.is_active).order_by(Vehicle.id)))
    categories = list(db.scalars(select(ComplaintCategory.id).where(ComplaintCategory.is_active)))
    severities = list(db.scalars(select(Severity.id).where(Severity.is_active)))
    mediums = list(
        db.scalars(select(ComplaintMedium.id).where(ComplaintMedium.is_active, ComplaintMedium.is_system.is_(False)))
    )
    if not (officer and vehicles and categories and severities and mediums):
        raise SystemExit("Accounts or lists are missing. Run `python -m app.scripts.seed` first.")

    rng = random.Random(seed)
    batch = _batch(db)
    now = datetime.now(LOCAL)
    for number in range(count):
        vehicle = rng.choice(vehicles)
        status = rng.choices(list(STATUSES), weights=list(STATUSES.values()))[0]
        l2 = area_officers.get(vehicle.registered_area_id)
        if status == ComplaintStatus.FORWARDED and l2 is None:
            status = ComplaintStatus.INCOMPLETE  # no officer to forward to
        when = now - timedelta(days=rng.randrange(0, 180), minutes=rng.randrange(0, 1440))
        subject = rng.choice(SUBJECTS)
        complaint = Complaint(
            status=status,
            synthetic_batch_id=batch.id,
            entered_by_user_id=officer.id,
            medium_id=rng.choice(mediums),
            is_anonymous=True,
            complaint_date=when.date(),
            created_at=when,
            updated_at=when,
            vehicle_id=vehicle.id,
            vehicle_number_entered=vehicle.vehicle_number,
            area_id=vehicle.registered_area_id,
            category_id=rng.choice(categories),
            severity_id=rng.choice(severities),
            subject=f"{MARKER} {subject}",
            description=f"{MARKER} {subject}. Sample complaint for testing, not a real case.",
        )
        if status in (ComplaintStatus.FORWARDED, ComplaintStatus.INCOMPLETE):
            complaint.registered_at = when
            # The table needs a reference at once; the real one is made from the row id below.
            complaint.reference_number = f"TEMP-{batch.id}-{number}-{rng.randrange(10**12)}"
        if status == ComplaintStatus.INCOMPLETE:
            complaint.paused_since = when
        elif status == ComplaintStatus.FORWARDED:
            complaint.forwarded_at = when
            complaint.assigned_l2_user_id = l2
        elif status == ComplaintStatus.REJECTED:
            complaint.rejection_type = RejectionType.INVALID
            complaint.rejection_reason = f"{MARKER} Sample rejection."
            complaint.rejected_at = when
        db.add(complaint)
        if complaint.reference_number:
            db.flush()
            complaint.reference_number = f"SPRPTA-{when.year}-{complaint.id:06d}"
    db.commit()
    return count


def report(db: Session) -> dict[str, dict[str, int]]:
    """Counts only; nothing is changed and no names are read."""

    def total(model, *conditions) -> int:
        return db.scalar(select(func.count()).select_from(model).where(*conditions)) or 0

    def grouped(column, join=None) -> dict[str, int]:
        query = select(column, func.count()).select_from(Complaint)
        if join is not None:
            query = query.outerjoin(*join)
        return {str(name or "(none)"): count for name, count in db.execute(query.group_by(column).order_by(column))}

    return {
        "records": {
            "vehicles": total(Vehicle),
            "people": total(Person),
            "daily trips": total(DailyTrip),
            "complaints": total(Complaint),
            "of them simulated": total(Complaint, Complaint.synthetic_batch_id.is_not(None)),
        },
        "complaints by status": grouped(Complaint.status),
        "complaints by category": grouped(ComplaintCategory.name, (ComplaintCategory, ComplaintCategory.id == Complaint.category_id)),
        "complaints by severity": grouped(Severity.name, (Severity, Severity.id == Complaint.severity_id)),
        "complaints by area": grouped(Area.name, (Area, Area.id == Complaint.area_id)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["report", "add"])
    parser.add_argument("--count", type=int, default=100, help=f"how many complaints to add (up to {MAX_COUNT})")
    parser.add_argument("--confirm", action="store_true", help="really write to the database")
    args = parser.parse_args()
    check_environment()
    print(f"Database: {urlparse(settings.database_url.replace('+psycopg', '')).path.lstrip('/')} (development)\n")
    with SessionLocal() as db:
        if args.command == "add":
            if not args.confirm:
                print(f"Would add {args.count} sample complaints. Nothing was written; add --confirm to do it.")
                return
            print(f"Added {add(db, args.count)} sample complaints.\n")
        for title, counts in report(db).items():
            print(title)
            for name, count in counts.items():
                print(f"  {name:28} {count:>8}")


if __name__ == "__main__":
    main()
