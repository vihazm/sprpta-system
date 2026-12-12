"""DEVELOPMENT ONLY: a read-only report of the synthetic and demonstration data in this database. It deletes nothing.

    python -m app.scripts.dev_data_report

It shows what is real-looking and what is synthetic, and which rows stand in the way of removing any of it, so that a
cleanup can be decided by a person with the facts. There is deliberately no delete option here:

  * `audit_log` is append-only (a database trigger refuses changes), and complaints are referenced by it, so a complaint
    that has audit events cannot be removed without breaking that guarantee.
  * Master data (vehicles, categories, areas, routes), real complainant accounts and recommendations must never be touched.
  * The shared development database is other people's too.

If a clean demonstration database is wanted, make a separate one and seed it instead (migrate, `app.scripts.seed`, then
`app.scripts.seed_complaint_fixtures --confirm`), as described in backend/INTAKE.md.

Before any deletion, take a backup, for example:

    pg_dump --format=custom --file sprpta_backup.dump <database name>

and keep the file out of Git (the repository ignores *.dump). It refuses to run unless APP_ENV=development and the
database is on this computer.
"""

from urllib.parse import urlparse

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import SessionLocal
from app.models import (
    AuditLog,
    Complaint,
    ComplaintAttachment,
    ComplaintIntake,
    DailyTrip,
    Recommendation,
    SyntheticBatch,
)
from app.scripts.seed_dev_complaints import check_environment


def _count(db: Session, query) -> int:
    return db.scalar(query) or 0


def main() -> None:
    check_environment()
    name = urlparse(settings.database_url.replace("+psycopg", "")).path.lstrip("/")
    print(f"Database: {name} (development). Read-only report; nothing is changed.\n")
    with SessionLocal() as db:
        total = _count(db, select(func.count()).select_from(Complaint))
        batch_rows = db.execute(
            select(SyntheticBatch.name, SyntheticBatch.scale, func.count(Complaint.id))
            .join(Complaint, Complaint.synthetic_batch_id == SyntheticBatch.id, isouter=True)
            .group_by(SyntheticBatch.id)
            .order_by(SyntheticBatch.id)
        ).all()
        synthetic = _count(db, select(func.count()).select_from(Complaint).where(Complaint.synthetic_batch_id.is_not(None)))
        dev_test = _count(db, select(func.count()).select_from(Complaint).where(Complaint.client_request_id.like("dev-test-%")))
        portal = _count(db, select(func.count()).select_from(Complaint).where(Complaint.submitted_via_portal))
        print(f"Complaints: {total}")
        print(f"  in a synthetic batch:      {synthetic}")
        for batch, scale, count in batch_rows:
            print(f"    - {batch} ({scale}): {count}")
        print(f"  [DEV-TEST] samples:        {dev_test}")
        print(f"  submitted through portal:  {portal}  (never treated as removable)")
        print(f"  neither synthetic nor sample: {total - synthetic - dev_test}  (could be real: leave alone)")
        print()
        print("What stands in the way of removing complaints:")
        audited = _count(db, select(func.count(func.distinct(AuditLog.complaint_id))).where(AuditLog.complaint_id.is_not(None)))
        print(f"  complaints with audit events (append-only, cannot be removed): {audited}")
        print(f"  attachments (evidence files): {_count(db, select(func.count()).select_from(ComplaintAttachment))}")
        print(f"  stored intakes:               {_count(db, select(func.count()).select_from(ComplaintIntake))}")
        print()
        print("Daily operation records (shared with Admin and Level 2, kept):")
        print(f"  daily trips: {_count(db, select(func.count()).select_from(DailyTrip))}, "
              f"of which synthetic: {_count(db, select(func.count()).select_from(DailyTrip).where(DailyTrip.synthetic_batch_id.is_not(None)))}")
        print(f"Recommendations (never removed here): {_count(db, select(func.count()).select_from(Recommendation))}")
        size = db.scalar(text("select pg_size_pretty(pg_database_size(current_database()))"))
        print(f"\nDatabase size: {size}")
        print("\nNothing was deleted. See this file's header for the backup command and for how to get a clean demo database.")


if __name__ == "__main__":
    main()
