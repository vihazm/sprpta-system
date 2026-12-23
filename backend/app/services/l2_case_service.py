"""The Level 2 area officer's cases (UC-L2-01, 02, 04, 05 and 07).

An officer sees only the cases of their own area, from Forwarded onward. Opening a Forwarded case moves it to
Under review. The officer then records a decision and creates the solution document, which moves the case to
Awaiting implementation, or escalates it to Level 3 with a reason. Every move is written to the audit trail.

Overdue is a flag, never a status: a case is overdue when the time target of its stage has passed, counted in
calendar days from registration without the time it spent Incomplete. Decide-by applies until the solution document
is created (the decision alone can still change), and close-by after that. When the ground staff mark the work
done, the officer approves it and only then is the case Closed (MSG-3 goes out).

Level 3 follows the same steps for the cases escalated to it (UC-L3-02), so the finder and the deciding check below
depend on the officer's role. The Level 3 list and dashboard are in l3_case_service.
"""

from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

from sqlalchemy import DateTime, and_, case, false, func, or_, select, type_coerce
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.enums import ComplaintStatus, DecisionAction, DecisionOutcome, MessageType
from app.core.l2_limits import DUE_SOON_DAYS
from app.core.roles import UserRole
from app.core.timezone import LOCAL
from app.models import (
    Area,
    AuditLog,
    CaseDecision,
    Complaint,
    ComplaintAttachment,
    ComplaintCategory,
    ComplaintDutySnapshot,
    ComplaintMedium,
    ComplaintTargetType,
    DuplicateCheck,
    Escalation,
    ImplementationRecord,
    Permit,
    Person,
    RouteStand,
    Severity,
    SolutionDocument,
    User,
    Vehicle,
)
from app.schemas.l2_cases import (
    AreaStatistics,
    AttachmentInfo,
    CaseDetail,
    CaseFilter,
    CasePage,
    CaseRow,
    CaseSort,
    CategoryCount,
    DashboardOut,
    DecisionBody,
    DecisionOut,
    DuplicateDecision,
    EarlierCase,
    EscalateBody,
    EscalationOut,
    HistoryEntry,
    ImplementationOut,
    SeverityFilter,
    SolutionDocumentBody,
    SolutionDocumentOut,
    TimeTarget,
)
from app.services import (
    audit_service,
    l2_recommendation_service,
    l2_watchlist_service,
    messaging_service,
    rating_service,
    solution_pdf,
)
from app.services.auth_service import Principal
from app.services.complaint_attachment_service import storage_root
from app.services.complaint_intake_service import ComplaintError

PAGE_SIZE = 10
ROUTED = (
    ComplaintStatus.FORWARDED,
    ComplaintStatus.UNDER_REVIEW,
    ComplaintStatus.AWAITING_IMPLEMENTATION,
    ComplaintStatus.DONE_AWAITING_APPROVAL,
    ComplaintStatus.ESCALATED,
    ComplaintStatus.CLOSED,
)
DECIDING = (ComplaintStatus.FORWARDED, ComplaintStatus.UNDER_REVIEW)
IMPLEMENTING = (ComplaintStatus.AWAITING_IMPLEMENTATION, ComplaintStatus.DONE_AWAITING_APPROVAL)
FILE_VIEWS = ("attachment.view", "solution_document.view")  # kept in the audit trail, left out of the case History

# The four severities by rank. The names can be edited by the administrator, the ranks cannot.
SEVERITY_KEYS = {1: "critical", 2: "high", 3: "medium", 4: "low"}
SEVERITY_RANKS = {key: rank for rank, key in SEVERITY_KEYS.items()}


def severity_key(rank: int) -> str:
    return SEVERITY_KEYS.get(rank, "medium")

ACTION_LABEL = {
    DecisionAction.WARNING: "Warning",
    DecisionAction.FINE: "Fine",
    DecisionAction.SUSPENSION: "Suspension",
    DecisionAction.LEGAL_ACTION: "Legal action",
    DecisionAction.NO_ACTION: "No action",
}
OUTCOME_LABEL = {
    DecisionOutcome.SUBSTANTIATED: "substantiated",
    DecisionOutcome.PARTLY_SUBSTANTIATED: "partly substantiated",
    DecisionOutcome.NOT_SUBSTANTIATED: "not substantiated",
}


# ---------------------------------------------------------------- time targets


def _awaiting_decision():
    """True for a case the officer has not decided yet, that is, with no solution document."""
    return Complaint.status.in_(DECIDING)


def due_at(level3: bool = False):
    """When the time target of the case's current stage passes; empty when that level has no target for it.

    An escalated case is Level 3's from then on, including after Level 3 decides it. Level 2's targets therefore
    stop at the escalation, and Level 3's (decide-by while Escalated, close-by after) apply to the cases it owns.
    """
    deciding = Complaint.status == ComplaintStatus.ESCALATED if level3 else _awaiting_decision()
    owned_after_decision = Complaint.escalated_at.is_not(None) if level3 else Complaint.escalated_at.is_(None)
    days = case(
        (deciding, Severity.decide_days),
        (and_(Complaint.status.in_(IMPLEMENTING), owned_after_decision), Severity.close_days),
    )
    due = Complaint.registered_at + Complaint.paused_total + func.make_interval(0, 0, 0, days)
    return type_coerce(due, DateTime(timezone=True))


def overdue(level3: bool = False):
    """True for a case past the target of its current stage. Needs Severity joined. Also used by the statistics."""
    return func.coalesce(due_at(level3) < func.now(), false())


def days_left(due: datetime | None, now: datetime) -> int | None:
    """Local calendar days from today to the day the target falls on: 0 on the day itself, negative once past."""
    return (due.astimezone(LOCAL).date() - now.astimezone(LOCAL).date()).days if due else None


def is_due_soon(due: datetime | None, now: datetime) -> bool:
    """Not overdue yet, and the target falls within DUE_SOON_DAYS calendar days (today included)."""
    left = days_left(due, now)
    return due is not None and due >= now and left is not None and left <= DUE_SOON_DAYS


def due_kind(c: Complaint, level3: bool = False) -> str | None:
    if c.status == ComplaintStatus.ESCALATED:
        return "decide" if level3 else None
    if c.status in DECIDING:
        return "decide"
    return "close" if c.status in IMPLEMENTING and (c.escalated_at is not None) == level3 else None


def is_level3(officer: Principal) -> bool:
    return officer.role == UserRole.L3


# ---------------------------------------------------------------- the officer's area


def _area_id(officer: Principal) -> int:
    if officer.area_id is None:
        raise ComplaintError(403, "no_area", "Your account has no area yet. Ask the administrator to set one.")
    return officer.area_id


def in_area_id(area_id: int) -> list:
    """The cases that reached an area's officer, from Forwarded onward."""
    return [Complaint.area_id == area_id, Complaint.status.in_(ROUTED)]


def _in_area(officer: Principal) -> list:
    """Cases belong to the area, not to a person: a replacement officer carries on with the predecessor's cases.

    `assigned_l2_user_id` only records who a case was forwarded to; each action records who took it.
    """
    return in_area_id(_area_id(officer))


def _scope(officer: Principal) -> list:
    """What the officer may open: an area officer's area, or for Level 3 the cases escalated to it (decided or not)."""
    return [Complaint.escalated_at.is_not(None)] if is_level3(officer) else _in_area(officer)


def _find(db: Session, officer: Principal, complaint_id: int, *, lock: bool = False) -> Complaint:
    """The case, if the officer may open it. Any other case is reported as missing."""
    query = select(Complaint).where(Complaint.id == complaint_id, *_scope(officer))
    complaint = db.scalar(query.with_for_update() if lock else query)
    if complaint is None:
        where = "escalated to you" if is_level3(officer) else "in your area"
        raise ComplaintError(404, "not_found", f"That case does not exist {where}.")
    return complaint


def _count(db: Session, *conditions) -> int:
    query = select(func.count()).select_from(Complaint).join(Severity, Severity.id == Complaint.severity_id)
    return db.scalar(query.where(*conditions)) or 0


def _counts(db: Session, conditions: list) -> dict[str, int]:
    rows = db.execute(
        select(Complaint.status, func.count())
        .join(Severity, Severity.id == Complaint.severity_id)
        .where(*conditions)
        .group_by(Complaint.status)
    ).all()
    counts = {status.value: 0 for status in ROUTED}
    counts.update({status.value: n for status, n in rows})
    counts["all"] = sum(counts.values())
    counts["overdue"] = _count(db, *conditions, overdue())
    return counts


def _rows(db: Session, conditions: list, *, sort: CaseSort, limit: int, offset: int = 0) -> list[CaseRow]:
    due = due_at()
    order = (
        [overdue().desc(), due.asc().nulls_last(), Severity.rank, Complaint.id]
        if sort == "urgent"
        else [Complaint.forwarded_at.desc(), Complaint.id.desc()]
    )
    rows = db.execute(
        select(Complaint, Severity.rank, due)
        .join(Severity, Severity.id == Complaint.severity_id)
        .where(*conditions)
        .order_by(*order)
        .limit(limit)
        .offset(offset)
    ).all()
    now = datetime.now(LOCAL)
    return [
        CaseRow(
            id=c.id,
            reference_number=c.reference_number,
            status=c.status,
            subject=c.subject,
            vehicle_number=c.vehicle_number_entered,
            severity=severity_key(rank),
            forwarded_at=c.forwarded_at,
            due_kind=due_kind(c),
            due_at=due,
            overdue=due is not None and due < now,
            due_soon=is_due_soon(due, now),
        )
        for c, rank, due in rows
    ]


# ---------------------------------------------------------------- lists


def list_cases(
    db: Session,
    officer: Principal,
    *,
    status: CaseFilter | None,
    severity: SeverityFilter | None,
    search: str,
    sort: CaseSort,
    page: int,
) -> CasePage:
    base = _in_area(officer)
    if severity:
        base.append(Severity.rank == SEVERITY_RANKS[severity])
    term = search.strip()
    if term:
        base.append(
            or_(
                Complaint.reference_number.icontains(term, autoescape=True),
                Complaint.subject.icontains(term, autoescape=True),
                Complaint.vehicle_number_entered.icontains(term, autoescape=True),
            )
        )
    counts = _counts(db, base)
    if status == "overdue":
        base.append(overdue())
    elif status:
        base.append(Complaint.status == ComplaintStatus(status))

    total = counts[status] if status else counts["all"]
    page = min(page, max(1, -(-total // PAGE_SIZE)))  # a page past the end shows the last one
    items = _rows(db, base, sort=sort, limit=PAGE_SIZE, offset=(page - 1) * PAGE_SIZE)
    return CasePage(items=items, total=total, page=page, page_size=PAGE_SIZE, counts=counts)


def dashboard(db: Session, officer: Principal) -> DashboardOut:
    area = _in_area(officer)
    now = datetime.now(LOCAL)
    today = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month = today.replace(day=1)
    waiting = [*area, _awaiting_decision()]

    next_case = _rows(db, waiting, sort="urgent", limit=1)
    # Counted like the time targets: from registration to the solution document, without the time spent Incomplete.
    average = db.scalar(
        select(
            func.avg(func.extract("epoch", Complaint.decided_at - Complaint.registered_at - Complaint.paused_total))
        ).where(Complaint.area_id == _area_id(officer), Complaint.decided_at >= month)
    )
    targets = db.scalars(select(Severity).where(Severity.is_active).order_by(Severity.rank))
    return DashboardOut(
        counts=_counts(db, area),
        arrived_today=_count(db, *area, Complaint.forwarded_at >= today),
        decided_today=db.scalar(  # a case counts as decided once its solution document exists
            select(func.count())
            .select_from(SolutionDocument)
            .where(SolutionDocument.generated_by_user_id == officer.id, SolutionDocument.generated_at >= today)
        )
        or 0,
        closed_this_month=_count(db, *area, Complaint.closed_at >= month),
        urgent=_count(db, *waiting, Severity.rank == 1),
        next_case_id=next_case[0].id if next_case else None,
        overdue=_rows(db, [*area, overdue()], sort="urgent", limit=5),
        average_decide_days=round(float(average) / 86400, 1) if average is not None else None,
        targets=[
            TimeTarget(severity=severity_key(s.rank), forward_days=s.forward_days, decide_days=s.decide_days, close_days=s.close_days)
            for s in targets
        ],
        recommendations=l2_recommendation_service.latest(db, limit=4),
        statistics=_statistics(db, officer, since=today - timedelta(days=365)),
    )


def _statistics(db: Session, officer: Principal, *, since: datetime) -> AreaStatistics:
    """The area over the last 12 months: the most common categories and how decided cases turned out."""
    area = [*_in_area(officer), Complaint.forwarded_at >= since]
    categories = db.execute(
        select(ComplaintCategory.name, func.count())
        .join(Complaint, Complaint.category_id == ComplaintCategory.id)
        .where(*area)
        .group_by(ComplaintCategory.name)
        .order_by(func.count().desc(), ComplaintCategory.name)
        .limit(5)
    ).all()
    outcomes = db.execute(
        select(CaseDecision.outcome, func.count())
        .join(Complaint, Complaint.id == CaseDecision.complaint_id)
        .where(*area, Complaint.decided_at.is_not(None))
        .group_by(CaseDecision.outcome)
    ).all()
    return AreaStatistics(
        cases=_count(db, *area),
        categories=[CategoryCount(name=name, count=n) for name, n in categories],
        outcomes={outcome.value: n for outcome, n in outcomes},
    )


# ---------------------------------------------------------------- one case


def _name(db: Session, model, row_id: int | None, attribute: str = "name") -> str | None:
    row = db.get(model, row_id) if row_id else None
    return getattr(row, attribute) if row else None


def _user_name(db: Session, user_id: int | None) -> str:
    return _name(db, User, user_id, "full_name") or "Unknown"


def _earlier(db: Session, c: Complaint, *, level3: bool) -> list[EarlierCase]:
    """Earlier cases against the same vehicle or the same person, with what was decided.

    Only cases that reached Level 2 are listed (not drafts, incomplete or rejected ones). Drivers and conductors
    work across areas, so cases of other areas are listed too, as a summary only: the officer cannot open them.
    Level 3 can open only the earlier cases that were escalated to it.
    """
    same = [Complaint.vehicle_id == c.vehicle_id]
    if c.subject_person_id:
        same.append(Complaint.subject_person_id == c.subject_person_id)
    rows = db.execute(
        select(Complaint, CaseDecision, Area.name)
        .outerjoin(CaseDecision, CaseDecision.complaint_id == Complaint.id)
        .outerjoin(Area, Area.id == Complaint.area_id)
        .where(
            or_(*same),
            Complaint.id != c.id,
            Complaint.status.in_(ROUTED),
            Complaint.registered_at < c.registered_at,
        )
        .order_by(Complaint.registered_at.desc())
        .limit(10)
    ).all()
    return [
        EarlierCase(
            id=e.id,
            reference_number=e.reference_number,
            subject=e.subject,
            status=e.status,
            registered_at=e.registered_at,
            area=area,
            own_area=e.escalated_at is not None if level3 else e.area_id == c.area_id,
            action=d.action if d else None,
            outcome=d.outcome if d else None,
        )
        for e, d, area in rows
    ]


def _history(db: Session, complaint_id: int) -> list[HistoryEntry]:
    rows = db.execute(
        select(AuditLog, User.full_name)
        .outerjoin(User, User.id == AuditLog.actor_user_id)
        .where(AuditLog.complaint_id == complaint_id, AuditLog.action.not_in(FILE_VIEWS))  # views would crowd it
        .order_by(AuditLog.id)
    ).all()
    return [
        HistoryEntry(
            occurred_at=a.occurred_at,
            actor_name=name,
            actor_role=a.actor_role,
            action=a.action,
            from_status=a.from_status,
            to_status=a.to_status,
            reason=a.reason,
        )
        for a, name in rows
    ]


def case_detail(db: Session, c: Complaint, *, level3: bool = False) -> CaseDetail:
    severity = db.get(Severity, c.severity_id)
    due = db.scalar(
        select(due_at(level3)).select_from(Complaint).join(Severity, Severity.id == Complaint.severity_id).where(Complaint.id == c.id)
    )
    vehicle = db.get(Vehicle, c.vehicle_id) if c.vehicle_id else None
    history = _history(db, c.id)
    forwarded = next((h for h in reversed(history) if h.action == "complaint.forward"), None)
    attachments = db.scalars(
        select(ComplaintAttachment)
        .where(ComplaintAttachment.complaint_id == c.id, ComplaintAttachment.removed_at.is_(None))
        .order_by(ComplaintAttachment.id)
    )
    duplicates = db.execute(
        select(DuplicateCheck.link_type, Complaint.reference_number)
        .join(Complaint, Complaint.id == DuplicateCheck.candidate_complaint_id)
        .where(DuplicateCheck.complaint_id == c.id)
        .order_by(DuplicateCheck.id)
    ).all()
    decision = db.scalar(select(CaseDecision).where(CaseDecision.complaint_id == c.id))
    document = db.scalar(select(SolutionDocument).where(SolutionDocument.complaint_id == c.id))
    escalation = db.scalar(select(Escalation).where(Escalation.complaint_id == c.id))
    record = db.scalar(select(ImplementationRecord).where(ImplementationRecord.complaint_id == c.id))
    duty = db.scalar(select(ComplaintDutySnapshot).where(ComplaintDutySnapshot.complaint_id == c.id))

    return CaseDetail(
        id=c.id,
        reference_number=c.reference_number,
        status=c.status,
        severity=severity_key(severity.rank),
        due_kind=due_kind(c, level3),
        due_at=due,
        overdue=due is not None and due < datetime.now(LOCAL),
        subject=c.subject,
        description=c.description,
        category=_name(db, ComplaintCategory, c.category_id),
        target=_name(db, ComplaintTargetType, c.target_type_id),
        accused=_name(db, Person, c.subject_person_id, "full_name") or c.subject_person_text,
        medium=_name(db, ComplaintMedium, c.medium_id),
        is_anonymous=c.is_anonymous,
        complainant=c.complainant_name,
        has_contact=bool(c.contact_phone or c.contact_email),
        complainant_type=c.complainant_type,
        complaint_date=c.complaint_date,
        incident_time=c.incident_time,
        incident_location=c.incident_location,
        bus_verification=c.bus_verification,
        driver_on_duty=duty.driver_name if duty else None,
        conductor_on_duty=duty.conductor_name if duty else None,
        vehicle_number=vehicle.vehicle_number if vehicle else c.vehicle_number_entered,
        vehicle_type=vehicle.vehicle_type.value if vehicle else None,
        permit_number=_name(db, Permit, c.permit_id, "permit_number"),
        owner=_name(db, Person, c.owner_person_id, "full_name"),
        route_stand=_name(db, RouteStand, c.route_stand_id),
        area=_name(db, Area, c.area_id),
        registered_at=c.registered_at,
        forwarded_at=c.forwarded_at,
        forwarded_by=forwarded.actor_name if forwarded else None,
        attachments=[AttachmentInfo.model_validate(a, from_attributes=True) for a in attachments],
        earlier=_earlier(db, c, level3=level3),
        watchlist=None if level3 else l2_watchlist_service.hint(db, c),
        duplicates=[DuplicateDecision(reference_number=ref, link_type=link) for link, ref in duplicates],
        history=history,
        decision=DecisionOut(
            action=decision.action,
            outcome=decision.outcome,
            reasoning=decision.reasoning,
            decided_by=_user_name(db, decision.decided_by_user_id),
            decided_at=decision.decided_at,
        )
        if decision
        else None,
        solution_document=SolutionDocumentOut(
            summary_text=document.summary_text,
            verdict_text=document.verdict_text,
            solution_details=document.solution_details,
            generated_by=_user_name(db, document.generated_by_user_id),
            generated_at=document.generated_at,
        )
        if document
        else None,
        implementation=ImplementationOut(
            done_by=_user_name(db, record.done_by_user_id),
            done_at=record.done_at,
            note=record.done_note,
            approved_by=_user_name(db, record.approved_by_user_id) if record.approved_by_user_id else None,
            approved_at=record.approved_at,
        )
        if record
        else None,
        escalation=EscalationOut(
            reason=escalation.reason,
            escalated_by=_user_name(db, escalation.escalated_by_user_id),
            escalated_at=escalation.escalated_at,
        )
        if escalation
        else None,
    )


def get_case(db: Session, officer: Principal, complaint_id: int) -> CaseDetail:
    return case_detail(db, _find(db, officer, complaint_id), level3=is_level3(officer))


# ---------------------------------------------------------------- moving it on


def _move(db: Session, officer: Principal, c: Complaint, to: ComplaintStatus, action: str, **audit) -> None:
    audit_service.record(
        db, officer, action=action, entity_type="complaints", entity_id=c.id,
        complaint_id=c.id, from_status=c.status, to_status=to, **audit,
    )
    c.status = to


def _start_review(db: Session, officer: Principal, c: Complaint) -> None:
    if c.status == ComplaintStatus.FORWARDED:
        c.review_started_at = datetime.now(LOCAL)
        _move(db, officer, c, ComplaintStatus.UNDER_REVIEW, "complaint.review")


def _must_be_deciding(officer: Principal, c: Complaint) -> None:
    deciding = (ComplaintStatus.ESCALATED,) if is_level3(officer) else DECIDING
    if c.status not in deciding:
        raise ComplaintError(409, "not_deciding", "This case is past the decision step.")


def start_review(db: Session, officer: Principal, complaint_id: int) -> CaseDetail:
    """Opening a Forwarded case moves it to Under review. Any other case is left as it is."""
    c = _find(db, officer, complaint_id, lock=True)
    _start_review(db, officer, c)
    db.commit()
    return case_detail(db, c, level3=is_level3(officer))


def record_decision(db: Session, officer: Principal, complaint_id: int, body: DecisionBody) -> CaseDetail:
    """Record the officer's decision (UC-L2-04). It can be changed until the solution document is created."""
    c = _find(db, officer, complaint_id, lock=True)
    _must_be_deciding(officer, c)
    _start_review(db, officer, c)
    now = datetime.now(LOCAL)
    decision = db.scalar(select(CaseDecision).where(CaseDecision.complaint_id == c.id))
    previous = (
        {"action": decision.action.value, "outcome": decision.outcome.value, "reasoning": decision.reasoning}
        if decision
        else None
    )
    if decision is None:
        decision = CaseDecision(complaint_id=c.id)
        db.add(decision)
    decision.decided_by_user_id = officer.id
    decision.action = body.action
    decision.outcome = body.outcome
    decision.reasoning = body.reasoning.strip()
    decision.decided_at = now  # no AI suggestion was asked for, so ai_followed stays empty
    db.flush()
    audit_service.record(
        db, officer, action="decision.update" if previous else "decision.create", entity_type="case_decisions",
        entity_id=decision.id, complaint_id=c.id,
        details={
            "previous": previous,
            "new": {"action": body.action.value, "outcome": body.outcome.value, "reasoning": decision.reasoning},
        },
    )
    db.commit()
    return case_detail(db, c, level3=is_level3(officer))


def create_solution_document(
    db: Session, officer: Principal, complaint_id: int, body: SolutionDocumentBody
) -> CaseDetail:
    """Generate the PDF from the decision (UC-L2-05). The case moves to Awaiting implementation."""
    c = _find(db, officer, complaint_id, lock=True)
    _must_be_deciding(officer, c)
    decision = db.scalar(select(CaseDecision).where(CaseDecision.complaint_id == c.id))
    if decision is None:
        raise ComplaintError(409, "no_decision", "Record the decision before creating the solution document.")

    now = datetime.now(LOCAL)
    verdict = f"{ACTION_LABEL[decision.action]}. The complaint is {OUTCOME_LABEL[decision.outcome]}."
    target = _name(db, ComplaintTargetType, c.target_type_id)
    accused = _name(db, Person, c.subject_person_id, "full_name") or c.subject_person_text
    pdf = solution_pdf.render(
        reference=c.reference_number,
        case_url=f"{settings.web_url.rstrip('/')}/is/cases?id={c.reference_number}",
        approver="The Chairman" if c.escalated_at else "The area officer",
        area=_name(db, Area, c.area_id) or "",
        vehicle=_name(db, Vehicle, c.vehicle_id, "vehicle_number") or c.vehicle_number_entered or "",
        route=_name(db, RouteStand, c.route_stand_id) or "",
        against=" – ".join(filter(None, [target, accused])) or "Not named",
        officer=_user_name(db, decision.decided_by_user_id),
        generated_at=now,
        summary=body.summary.strip(),
        verdict=verdict,
        reasoning=decision.reasoning,
        solution_details=body.solution_details.strip(),
    )
    stored = Path("solution-documents") / str(c.id) / f"{uuid4().hex}.pdf"
    file = storage_root() / stored
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(pdf)
    try:
        document = SolutionDocument(
            complaint_id=c.id,
            decision_id=decision.id,
            summary_text=body.summary.strip(),
            verdict_text=verdict,
            solution_details=body.solution_details.strip(),
            pdf_path=stored.as_posix(),
            generated_by_user_id=officer.id,
        )
        db.add(document)
        db.flush()
        c.decided_at = now  # the decision is final now, which ends the decide-by target
        _move(
            db, officer, c, ComplaintStatus.AWAITING_IMPLEMENTATION, "solution_document.create",
            details={"solution_document_id": document.id},
        )
        rating_service.record_snapshot(db, c.subject_person_id, "outcome_change")  # the outcome counts from now on
        db.commit()
    except Exception:
        db.rollback()
        file.unlink(missing_ok=True)  # no row points at the file, so do not leave it behind
        raise
    messaging_service.send_case_message(db, c, MessageType.DECIDED, solution_text=document.solution_details)
    return case_detail(db, c, level3=is_level3(officer))


def approve(db: Session, officer: Principal, complaint_id: int) -> CaseDetail:
    """Approve the work the ground staff marked as done (UC-L2-08). Only now is the case Closed.

    The complainant gets the thank-you message (MSG-3) when there is a contact on record.
    """
    c = _find(db, officer, complaint_id, lock=True)
    # An area officer can still open an escalated case, but whoever decided it approves it: the Chairman.
    if c.escalated_at is not None and not is_level3(officer):
        raise ComplaintError(409, "escalated", "This case was escalated, so the Chairman approves the work.")
    if c.status != ComplaintStatus.DONE_AWAITING_APPROVAL:
        raise ComplaintError(409, "not_awaiting_approval", "This case has no finished work waiting for your approval.")
    record = db.scalar(select(ImplementationRecord).where(ImplementationRecord.complaint_id == c.id))
    if record is None:
        raise ComplaintError(409, "not_awaiting_approval", "This case has no finished work waiting for your approval.")
    now = datetime.now(LOCAL)
    record.approved_by_user_id = officer.id
    record.approved_at = now
    c.closed_at = now
    _move(db, officer, c, ComplaintStatus.CLOSED, "implementation.approve")
    db.commit()
    messaging_service.send_case_message(db, c, MessageType.CLOSED)
    return case_detail(db, c, level3=is_level3(officer))


def escalate(db: Session, officer: Principal, complaint_id: int, body: EscalateBody) -> CaseDetail:
    """Pass the case to Level 3 with a reason (UC-L2-07). It leaves the officer's action list for good.

    A recorded decision is only a draft until the solution document exists, so it does not stop the escalation.
    It is withdrawn, since Level 3 records its own, and the audit entry keeps what it said.
    """
    c = _find(db, officer, complaint_id, lock=True)
    _must_be_deciding(officer, c)
    _start_review(db, officer, c)
    reason = body.reason.strip()
    now = datetime.now(LOCAL)
    draft = db.scalar(select(CaseDecision).where(CaseDecision.complaint_id == c.id))
    withdrawn = None
    if draft:
        withdrawn = {"action": draft.action.value, "outcome": draft.outcome.value, "reasoning": draft.reasoning}
        db.delete(draft)
    db.add(Escalation(complaint_id=c.id, escalated_by_user_id=officer.id, reason=reason, escalated_at=now))
    c.escalated_at = now
    _move(
        db, officer, c, ComplaintStatus.ESCALATED, "complaint.escalate", reason=reason,
        details={"withdrawn_decision": withdrawn} if withdrawn else None,
    )
    db.commit()
    return case_detail(db, c, level3=is_level3(officer))


# ---------------------------------------------------------------- files


def _record_view(db: Session, officer: Principal, action: str, entity_type: str, entity_id: int, complaint_id: int) -> None:
    """Opening a file shows personal data, so who opened what is kept in the audit trail."""
    audit_service.record(
        db, officer, action=action, entity_type=entity_type, entity_id=entity_id, complaint_id=complaint_id
    )
    db.commit()


def attachment_file(db: Session, officer: Principal, complaint_id: int, attachment_id: int) -> tuple[Path, str, str]:
    """The stored file of an attachment: path, display name and type."""
    _find(db, officer, complaint_id)
    attachment = db.scalar(
        select(ComplaintAttachment).where(
            ComplaintAttachment.id == attachment_id,
            ComplaintAttachment.complaint_id == complaint_id,
            ComplaintAttachment.removed_at.is_(None),
        )
    )
    if attachment is None:
        raise ComplaintError(404, "not_found", "That attachment does not exist.")
    path = storage_root() / attachment.storage_path
    if path.is_file():
        _record_view(db, officer, "attachment.view", "complaint_attachments", attachment.id, complaint_id)
    return path, attachment.file_name, attachment.mime_type


def solution_document_file(db: Session, officer: Principal, complaint_id: int) -> tuple[Path, str]:
    c = _find(db, officer, complaint_id)
    document = db.scalar(select(SolutionDocument).where(SolutionDocument.complaint_id == c.id))
    if document is None:
        raise ComplaintError(404, "not_found", "This case has no solution document yet.")
    path = storage_root() / document.pdf_path
    if path.is_file():
        _record_view(db, officer, "solution_document.view", "solution_documents", document.id, c.id)
    return path, f"Solution document {c.reference_number}.pdf"
