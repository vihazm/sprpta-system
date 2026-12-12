"""Rating appeals for Level 3 (UC-L3-07). Level 3 records an appeal (how one arrives is still open), and resolves it by
correcting the disputed complaint's outcome, moving the complaint to the right person, or leaving it as it is.

The rating is recalculated at once. The appeal keeps a snapshot from when it was lodged and one from when it was
resolved, so the change in score is on record, and every correction goes to the audit trail.
"""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, aliased

from app.core.enums import AppealStatus
from app.core.timezone import LOCAL
from app.models import CaseDecision, Complaint, Person, RatingAppeal, RatingSnapshot, Severity, User
from app.schemas.l3_ratings import AppealBody, AppealPage, AppealRow, ResolveBody
from app.services import audit_service, performance_service, rating_service
from app.services.auth_service import Principal
from app.services.complaint_intake_service import ComplaintError

MAX_LISTED = 200


def _query():
    recorder, resolver = aliased(User), aliased(User)
    before, after = aliased(RatingSnapshot), aliased(RatingSnapshot)
    return (
        select(
            RatingAppeal, Person.full_name, Complaint.reference_number, Severity.name, CaseDecision.outcome,
            recorder.full_name, resolver.full_name, before.score, after.score,
        )
        .join(Person, Person.id == RatingAppeal.person_id)
        .join(recorder, recorder.id == RatingAppeal.recorded_by_user_id)
        .outerjoin(resolver, resolver.id == RatingAppeal.resolved_by_user_id)
        .outerjoin(Complaint, Complaint.id == RatingAppeal.complaint_id)
        .outerjoin(Severity, Severity.id == Complaint.severity_id)
        .outerjoin(CaseDecision, CaseDecision.complaint_id == Complaint.id)
        .outerjoin(before, before.id == RatingAppeal.snapshot_before_id)
        .outerjoin(after, after.id == RatingAppeal.snapshot_after_id)
    )


def _row(values) -> AppealRow:
    a, person, reference, severity, outcome, recorded_by, resolved_by, before, after = values
    return AppealRow(
        id=a.id, person_id=a.person_id, person_name=person, complaint_id=a.complaint_id, reference_number=reference,
        severity=severity, outcome=outcome, reason=a.reason, status=a.status, recorded_by=recorded_by,
        lodged_at=a.lodged_at, resolved_by=resolved_by, resolved_at=a.resolved_at, resolution=a.resolution,
        score_before=float(before) if before is not None else None,
        score_after=float(after) if after is not None else None,
    )


def appeals_of(db: Session, person_id: int) -> list[AppealRow]:
    rows = db.execute(_query().where(RatingAppeal.person_id == person_id).order_by(RatingAppeal.id.desc())).all()
    return [_row(r) for r in rows]


def list_appeals(db: Session, status: AppealStatus | None) -> AppealPage:
    query = _query().order_by(RatingAppeal.id.desc()).limit(MAX_LISTED)
    if status:
        query = query.where(RatingAppeal.status == status)
    open_count = db.scalar(select(func.count()).where(RatingAppeal.status == AppealStatus.OPEN))
    items = [_row(r) for r in db.execute(query).all()]
    return AppealPage(items=items, total=len(items), open=open_count)


def get_appeal(db: Session, appeal_id: int) -> AppealRow:
    row = db.execute(_query().where(RatingAppeal.id == appeal_id)).one_or_none()
    if row is None:
        raise ComplaintError(404, "not_found", "That appeal does not exist.")
    return _row(row)


def lodge(db: Session, user: Principal, body: AppealBody) -> AppealRow:
    r = rating_service.rules(db)
    if rating_service.score_of(db, body.person_id, r) is None:
        raise ComplaintError(404, "not_rated", "That person does not have a rating.")
    if body.complaint_id is not None:
        disputed = db.scalar(
            select(Complaint.id)
            .join(CaseDecision, CaseDecision.complaint_id == Complaint.id)
            .where(Complaint.id == body.complaint_id, Complaint.subject_person_id == body.person_id)
        )
        if disputed is None:
            raise ComplaintError(422, "not_their_complaint", "That is not a decided complaint against this person.")
        already = db.scalar(
            select(RatingAppeal.id).where(
                RatingAppeal.complaint_id == body.complaint_id, RatingAppeal.status == AppealStatus.OPEN
            )
        )
        if already:
            raise ComplaintError(409, "already_open", "An appeal about this complaint is already open.")

    snapshot = rating_service.record_snapshot(db, body.person_id, "appeal")
    appeal = RatingAppeal(
        person_id=body.person_id, complaint_id=body.complaint_id, reason=body.reason.strip(),
        recorded_by_user_id=user.id, snapshot_before_id=snapshot.id,
    )
    db.add(appeal)
    db.flush()
    audit_service.record(
        db, user, action="rating.appeal_lodge", entity_type="rating_appeals", entity_id=appeal.id,
        complaint_id=body.complaint_id, details={"person_id": body.person_id},
    )
    db.commit()
    return get_appeal(db, appeal.id)


def resolve(db: Session, user: Principal, appeal_id: int, body: ResolveBody) -> AppealRow:
    appeal = db.scalar(select(RatingAppeal).where(RatingAppeal.id == appeal_id).with_for_update())
    if appeal is None:
        raise ComplaintError(404, "not_found", "That appeal does not exist.")
    if appeal.status == AppealStatus.RESOLVED:
        raise ComplaintError(409, "already_resolved", "This appeal has already been resolved.")
    if (body.outcome or body.relink_to_person_id) and appeal.complaint_id is None:
        raise ComplaintError(422, "needs_complaint", "Only an appeal about a complaint can change its outcome or person.")

    changed = [appeal.person_id]
    if appeal.complaint_id is not None:
        complaint = db.scalar(select(Complaint).where(Complaint.id == appeal.complaint_id).with_for_update())
        decision = db.scalar(select(CaseDecision).where(CaseDecision.complaint_id == complaint.id))
        if body.outcome and body.outcome != decision.outcome:
            audit_service.record(
                db, user, action="decision.correct", entity_type="case_decisions", entity_id=decision.id,
                complaint_id=complaint.id, details={"from": decision.outcome.value, "to": body.outcome.value},
            )
            decision.outcome = body.outcome
        target = body.relink_to_person_id
        if target and target != complaint.subject_person_id:
            if rating_service.score_of(db, target, rating_service.rules(db)) is None:
                raise ComplaintError(422, "not_rated", "A complaint can only be moved to a driver, conductor or staff member.")
            audit_service.record(
                db, user, action="complaint.relink", entity_type="complaints", entity_id=complaint.id,
                complaint_id=complaint.id, details={"from_person_id": complaint.subject_person_id, "to_person_id": target},
            )
            complaint.subject_person_id = target
            changed.append(target)
        db.flush()
        performance_service.sync_complaint(db, user, complaint, trigger="appeal")  # reversal and new events, never deletion

    after = rating_service.record_snapshot(db, appeal.person_id, "appeal")
    for person_id in changed[1:]:
        rating_service.record_snapshot(db, person_id, "relink")
    appeal.status = AppealStatus.RESOLVED
    appeal.resolved_by_user_id = user.id
    appeal.resolved_at = datetime.now(LOCAL)
    appeal.resolution = body.resolution.strip()
    appeal.snapshot_after_id = after.id
    audit_service.record(
        db, user, action="rating.appeal_resolve", entity_type="rating_appeals", entity_id=appeal.id,
        complaint_id=appeal.complaint_id, details={"person_id": appeal.person_id},
    )
    db.commit()
    return get_appeal(db, appeal.id)
