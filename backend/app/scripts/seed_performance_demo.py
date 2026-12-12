"""DEVELOPMENT ONLY: a deterministic demonstration data set for the Performance Leaderboard.

    python -m app.scripts.seed_performance_demo                 build it in the demo database (sprpta_demo_performance)
    python -m app.scripts.seed_performance_demo --database sprpta_demo_x   another demo database (name must start sprpta_demo)

It runs against a demo database, NOT the shared development database: the target (default sprpta_demo_performance,
created if missing) is set before the app is imported, must be named sprpta_demo*, and the script refuses sprpta_db,
sprpta_test and any production setting. The existing sprpta_demo database follows the Level 1 feature branch's migration
chain (a different 0012/0013), so it cannot take this branch's migrations and is left alone. It first brings the schema to head
and creates the usual demo accounts and lists (app.scripts.seed), then adds, all marked synthetic:

  - 50 drivers and 50 conductors (fictional names; registration IDs DRV-0001.. and CON-0001..), some with no complaints;
  - 500 complaints from 2026-01-01 to today (never a future date), with mixed statuses and outcomes, some with a
    person who is not verified, some decided by Level 3, some appealed;
  - every score comes from the real engine (performance_service) and the real appeal service: the script writes
    decisions and appeals, never a score.

It is repeatable: when the demonstration people already exist it adds nothing. To start again, drop the demo database.
The same seed gives the same people, complaints and scores on the same day (the data runs up to today).
"""

import argparse
import os
import random
import sys
from datetime import datetime, time, timedelta
from pathlib import Path

from dotenv import dotenv_values
from sqlalchemy.engine import make_url

PROTECTED = {"sprpta_db", "sprpta_test", "postgres"}
SEED = 20260101


def _point_at_database(name: str) -> None:
    """Set DATABASE_URL before anything imports the app, so nothing can reach another database by accident."""
    if name in PROTECTED or not name.startswith("sprpta_demo"):
        raise SystemExit(f"Refusing to seed '{name}': only databases named sprpta_demo* are seeded, never the shared development or test ones.")
    base = os.environ.get("DATABASE_URL") or dotenv_values(Path(__file__).resolve().parents[2] / ".env").get("DATABASE_URL")
    if not base:
        raise SystemExit("Set DATABASE_URL in backend/.env so the script can find the server.")
    url = make_url(base)
    os.environ["DATABASE_URL"] = url.set(database=name).render_as_string(hide_password=False)
    os.environ["APP_ENV"] = "development"
    import psycopg

    admin = url.set(drivername="postgresql", database="postgres").render_as_string(hide_password=False)
    with psycopg.connect(admin, autocommit=True) as conn:
        if not conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,)).fetchone():
            conn.execute(f'CREATE DATABASE "{name}"')
            print(f"Created database {name}")


def _target() -> str:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--database", default="sprpta_demo_performance")
    return parser.parse_known_args()[0].database


if __name__ == "__main__":
    _point_at_database(_target())

from sqlalchemy import func, select, update  # noqa: E402

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.core.enums import ComplaintStatus, DecisionAction, DecisionOutcome, PersonType, RejectionType  # noqa: E402
from app.core.roles import UserRole  # noqa: E402
from app.core.timezone import LOCAL  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.models import (  # noqa: E402
    Area,
    AuditLog,
    CaseDecision,
    Complaint,
    ComplaintCategory,
    ComplaintMedium,
    ComplaintTargetType,
    Escalation,
    PerformanceEvent,
    PerformanceProfile,
    Person,
    Severity,
    SyntheticBatch,
    User,
    Vehicle,
)
from app.schemas.l3_ratings import AppealBody, ResolveBody  # noqa: E402
from app.scripts import seed as base_seed  # noqa: E402
from app.services import audit_service, l3_appeal_service, performance_service as engine  # noqa: E402
from app.services.auth_service import Principal  # noqa: E402

BATCH = "performance-demo"
TEAM_LABEL = "DEMO-PERFORMANCE"
FIRST = ["Nuwan", "Kasun", "Saman", "Chamara", "Dilan", "Ruwan", "Anura", "Bimal", "Lasith", "Sudath", "Nimal", "Pradeep",
         "Janaka", "Mahesh", "Tharindu", "Isuru", "Asanka", "Roshan", "Gayan", "Upul", "Sampath", "Hasitha", "Dinesh", "Kamal",
         "Ajith", "Buddika"]
LAST = ["Perera", "Silva", "Fernando", "Jayasinghe", "Wickramasinghe", "Rathnayake", "Gunasekara", "Bandara", "Samaraweera",
        "Dissanayake", "Herath", "Weerasinghe", "Senanayake", "Abeysekara", "Karunaratne", "Liyanage", "Kodikara", "Amarasinghe"]


def _names(rng: random.Random, count: int, taken: set[str]) -> list[str]:
    names: list[str] = []
    while len(names) < count:
        name = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
        if name not in taken:
            taken.add(name)
            names.append(name)
    return names


def _principal(user: User) -> Principal:
    return Principal(kind="staff", id=user.id, role=user.role.value, name=user.full_name, area_id=user.area_id, session_id=0)


def _choice(rng: random.Random, weighted: list[tuple[object, float]]):
    return rng.choices([w[0] for w in weighted], weights=[w[1] for w in weighted])[0]


ACTIONS = {  # severity rank -> (action, weight)
    4: [(DecisionAction.WARNING, 70), (DecisionAction.FINE, 20), (DecisionAction.NO_ACTION, 10)],
    3: [(DecisionAction.WARNING, 55), (DecisionAction.FINE, 35), (DecisionAction.SUSPENSION, 10)],
    2: [(DecisionAction.WARNING, 25), (DecisionAction.FINE, 40), (DecisionAction.SUSPENSION, 30), (DecisionAction.LEGAL_ACTION, 5)],
    1: [(DecisionAction.FINE, 20), (DecisionAction.SUSPENSION, 45), (DecisionAction.LEGAL_ACTION, 35)],
}


def build(db) -> dict:
    now = datetime.now(LOCAL)
    start = datetime.combine(settings_period_start(db), time(), LOCAL)
    rng = random.Random(SEED)
    summary: dict = {}

    areas = list(db.scalars(select(Area).order_by(Area.id)))
    severities = {s.rank: s for s in db.scalars(select(Severity))}
    mediums = list(db.scalars(select(ComplaintMedium).order_by(ComplaintMedium.id)))
    categories = list(db.scalars(select(ComplaintCategory).order_by(ComplaintCategory.id)))
    targets = {t.code: t.id for t in db.scalars(select(ComplaintTargetType))}
    vehicles = list(db.scalars(select(Vehicle).where(Vehicle.is_active).order_by(Vehicle.id)))
    by_area = {a.id: [v for v in vehicles if v.registered_area_id == a.id] or vehicles for a in areas}
    l2 = {u.area_id: u for u in db.scalars(select(User).where(User.role == UserRole.L2))}
    l3 = db.scalar(select(User).where(User.role == UserRole.L3))
    l1 = db.scalar(select(User).where(User.role == UserRole.L1))

    batch = db.scalar(select(SyntheticBatch).where(SyntheticBatch.name == BATCH))
    if batch is None:
        batch = SyntheticBatch(name=BATCH, scale="demo", seed=SEED, config={"drivers": 50, "conductors": 50, "complaints": 500})
        db.add(batch)
        db.flush()

    existing = db.scalar(select(func.count()).select_from(Person).where(Person.team_label == TEAM_LABEL))
    if existing:
        summary["skipped"] = f"{existing} demonstration people already exist: nothing added"
        return summary

    # ---- people
    taken: set[str] = set(db.scalars(select(Person.full_name)))
    people: dict[str, list[Person]] = {"driver": [], "conductor": []}
    for role, kind, prefix in (("driver", PersonType.DRIVER, "DRV"), ("conductor", PersonType.CONDUCTOR, "CON")):
        for n, name in enumerate(_names(rng, 50, taken), start=1):
            person = Person(full_name=name, person_type=kind, staff_number=f"{prefix}-{n:04d}", team_label=TEAM_LABEL, synthetic_batch_id=batch.id)
            db.add(person)
            people[role].append(person)
    db.flush()
    home = {p.id: areas[i % len(areas)] for role in people for i, p in enumerate(people[role])}
    engine.ensure_all_profiles(db)
    for person_id, area in home.items():  # where each person mostly works (a display field, not part of the score)
        db.execute(update(PerformanceProfile).where(PerformanceProfile.person_id == person_id).values(area_id=area.id))

    # Who attracts complaints: 35 of each role, with a heavy tail; the other 15 of each have none.
    pool = {role: people[role][:35] for role in people}
    weight = {role: [1 / (i + 1) ** 0.7 for i in range(35)] for role in people}

    # ---- complaints
    span = (now - timedelta(hours=1) - start).total_seconds()
    rows = []
    for _ in range(500):
        registered = start + timedelta(seconds=rng.random() * span)
        rows.append(registered)
    rows.sort()

    statuses: dict[str, int] = {}
    pending_unattributed = 0
    for n, registered in enumerate(rows, start=1):
        target = _choice(rng, [("driver", 55), ("conductor", 33), ("owner", 6), ("bus_service", 6)])
        role = target if target in people else None
        person = None
        text = None
        if role:
            if rng.random() < 0.04:
                text = rng.choice(FIRST) + " " + rng.choice(LAST)  # named in the complaint, not matched to anyone
            else:
                person = rng.choices(pool[role], weights=weight[role])[0]
                if rng.random() < 0.015:  # a person of the other role: responsibility is not confirmed
                    other = "conductor" if role == "driver" else "driver"
                    person = rng.choice(pool[other])
        area = home[person.id] if person else rng.choice(areas)
        vehicle = rng.choice(by_area[area.id])
        severity = severities[_choice(rng, [(4, 35), (3, 35), (2, 22), (1, 8)])]
        officer = l2.get(area.id) or next(iter(l2.values()))
        age_days = (now - registered).days
        c = Complaint(
            reference_number=f"SPRPTA-2026-8{n:05d}", entered_by_user_id=l1.id, medium_id=rng.choice(mediums).id,
            complainant_name="Demo Complainant", contact_phone="0770000000", complaint_date=registered.date(),
            target_type_id=targets[target], subject=f"[DEMO] {target} complaint {n}", description="Demonstration complaint.",
            category_id=rng.choice(categories).id, severity_id=severity.id, subject_person_id=person.id if person else None,
            subject_person_text=text, vehicle_number_entered=vehicle.vehicle_number, vehicle_id=vehicle.id, area_id=area.id,
            assigned_l2_user_id=officer.id, registered_at=registered, forwarded_at=registered + timedelta(hours=4),
            synthetic_batch_id=batch.id,
        )
        roll = rng.random()
        decided_by, decide = officer, False
        if roll < 0.04:  # rejected by Level 1: never counts
            c.status, c.rejection_type, c.rejection_reason, c.rejected_at = ComplaintStatus.REJECTED, RejectionType.INVALID, "Demonstration: not a valid complaint.", registered + timedelta(hours=2)
            c.forwarded_at = c.assigned_l2_user_id = c.severity_id = c.vehicle_id = c.area_id = None
            c.category_id = c.medium_id = None
            c.subject_person_id = None
            c.reference_number = None
        elif age_days <= 45 and roll < 0.40:
            c.status = ComplaintStatus.FORWARDED
        elif age_days <= 45 and roll < 0.55:
            c.status, c.review_started_at = ComplaintStatus.UNDER_REVIEW, registered + timedelta(days=1)
        elif roll < 0.60 + (0.08 if age_days > 45 else 0) and rng.random() < 0.6:
            c.status, c.escalated_at = ComplaintStatus.ESCALATED, registered + timedelta(days=2)
            if age_days > 20 and rng.random() < 0.8:
                decided_by, decide = l3, True
        else:
            decide = True
        db.add(c)
        db.flush()
        if c.status == ComplaintStatus.ESCALATED:
            db.add(Escalation(complaint_id=c.id, escalated_by_user_id=officer.id, reason="Demonstration: beyond the area officer's powers.", escalated_at=c.escalated_at))

        if decide:
            decided_at = min(now - timedelta(minutes=5), registered + timedelta(days=rng.randint(1, 14), hours=rng.randint(0, 20)))
            outcome = _choice(rng, [(DecisionOutcome.SUBSTANTIATED, 48), (DecisionOutcome.PARTLY_SUBSTANTIATED, 12), (DecisionOutcome.NOT_SUBSTANTIATED, 40)])
            action = DecisionAction.NO_ACTION if outcome == DecisionOutcome.NOT_SUBSTANTIATED else _choice(rng, [(a, w) for a, w in ACTIONS[severity.rank]])
            db.add(CaseDecision(complaint_id=c.id, decided_by_user_id=decided_by.id, action=action, outcome=outcome, reasoning="Demonstration decision.", decided_at=decided_at))
            c.decided_at = decided_at
            if c.status != ComplaintStatus.ESCALATED:
                c.status = _choice(rng, [(ComplaintStatus.AWAITING_IMPLEMENTATION, 25), (ComplaintStatus.DONE_AWAITING_APPROVAL, 15), (ComplaintStatus.CLOSED, 60)])
                if c.status == ComplaintStatus.CLOSED:
                    c.closed_at = min(now - timedelta(minutes=1), decided_at + timedelta(days=rng.randint(1, 10)))
            else:
                c.status = ComplaintStatus.AWAITING_IMPLEMENTATION  # decided by Level 3: now being carried out
            db.flush()
            audit_service.record(db, _principal(decided_by), action="decision.create", entity_type="case_decisions", entity_id=None, complaint_id=c.id)
            for event in engine.sync_complaint(db, _principal(decided_by), c, trigger="decision"):
                if event.event_type == "pending_attribution":
                    pending_unattributed += 1
        statuses[c.status.value] = statuses.get(c.status.value, 0) + 1
        if n % 50 == 0:
            db.commit()
    db.commit()

    # ---- appeals through the real appeal service: overturned, moved to the right person, or still open
    chair = _principal(l3)
    deducted = list(db.scalars(select(PerformanceEvent).where(PerformanceEvent.event_type == "deduction").order_by(PerformanceEvent.id)))
    rng.shuffle(deducted)
    appealed = {"overturned": 0, "moved": 0, "open": 0}
    for i, event in enumerate(deducted[:16]):
        row = l3_appeal_service.lodge(db, chair, AppealBody(person_id=event.person_id, complaint_id=event.complaint_id, reason="Demonstration appeal: the record does not support this outcome."))
        if i < 8:
            l3_appeal_service.resolve(db, chair, row.id, ResolveBody(resolution="Overturned after review.", outcome=DecisionOutcome.NOT_SUBSTANTIATED))
            appealed["overturned"] += 1
        elif i < 13:
            same_role = [p for p in people[event.role] if p.id != event.person_id]
            l3_appeal_service.resolve(db, chair, row.id, ResolveBody(resolution="Moved to the person who was on duty.", relink_to_person_id=rng.choice(same_role).id))
            appealed["moved"] += 1
        else:
            appealed["open"] += 1

    # ---- three pending attributions resolved by an authorised officer; the rest stay pending
    pending = list(db.scalars(
        select(PerformanceEvent).where(PerformanceEvent.event_type == "pending_attribution").order_by(PerformanceEvent.id)
    ))
    resolved_pending = 0
    for event in pending[:3]:
        c = db.get(Complaint, event.complaint_id)
        if c.subject_person_id is None:
            engine.resolve_attribution(db, chair, c.id, rng.choice(pool[event.role]).id, "Demonstration: confirmed from the duty record.")
            resolved_pending += 1
    db.commit()

    rebuilt = engine.rebuild_projections(db, None)
    db.commit()
    summary.update(
        statuses=statuses, appeals=appealed, attributions_resolved=resolved_pending, rebuild=rebuilt,
        events=dict(db.execute(select(PerformanceEvent.event_type, func.count()).group_by(PerformanceEvent.event_type)).all()),
        audit_rows=db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action.like("performance.%"))),
        complaints=db.scalar(select(func.count()).select_from(Complaint).where(Complaint.synthetic_batch_id == batch.id)),
        latest_complaint=str(db.scalar(select(func.max(Complaint.registered_at)).where(Complaint.synthetic_batch_id == batch.id)))[:19],
        earliest_complaint=str(db.scalar(select(func.min(Complaint.registered_at)).where(Complaint.synthetic_batch_id == batch.id)))[:19],
    )
    profiles = db.execute(select(PerformanceProfile.role, PerformanceProfile.band, func.count()).group_by(PerformanceProfile.role, PerformanceProfile.band)).all()
    summary["bands"] = {f"{r}/{b}": n for r, b, n in sorted(profiles)}
    summary["people_without_complaints"] = {
        role: len([p for p in people[role] if not db.scalar(select(func.count()).select_from(Complaint).where(Complaint.subject_person_id == p.id))])
        for role in people
    }
    return summary


def settings_period_start(db):
    return engine.active_policy(db).period_start


def main() -> None:
    database = make_url(settings.database_url).database
    if database in PROTECTED or settings.app_env != "development":
        raise SystemExit(f"Refusing to run against '{database}'.")
    print(f"Database: {database}")
    command.upgrade(Config(str(Path(__file__).resolve().parents[2] / "alembic.ini")), "head")
    base_seed.main()
    with SessionLocal() as db:
        summary = build(db)
    for key, value in summary.items():
        print(f"{key}: {value}")


if __name__ == "__main__":
    if "pytest" in sys.modules:  # pragma: no cover
        raise SystemExit("Not meant to run inside the test suite.")
    main()
