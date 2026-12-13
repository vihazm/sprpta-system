"""Level 1 deadline alerts and the notification centre.

The alerts are worked out from the complaints every time they are asked for, so the same situation can never be notified
twice: each has a stable key (`kind:complaint id`). Only the read marker is stored (notification_reads). The deadlines are
the `l1_alert_rules` setting (proposals, not SPRPTA policy). Alerts are only nudges: they change no complaint.

    portal_soon / portal_overdue   a portal submission has waited for the Level 1 check
    incomplete_stale               an incomplete case has waited for its missing details
    draft_stale                    a draft has been left unfinished
    forwarded_overdue              a case this officer entered has passed its Level 2 or 3 time target
"""

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.enums import ComplaintStatus as S
from app.core.timezone import LOCAL
from app.models import Complaint, NotificationRead, Severity, SystemSetting
from app.schemas.l1_complaints import Notification, NotificationList
from app.services import l2_case_service as cases
from app.services.auth_service import Principal

SETTING_KEY = "l1_alert_rules"
DEFAULTS = {"portal_soon_hours": 18, "portal_due_hours": 24, "incomplete_after_days": 7, "draft_after_days": 3, "forwarded_overdue": True}
URGENCY = {"overdue": 0, "soon": 1, "info": 2}
LIMIT = 200
SHOWN = 50


def rules(db: Session) -> dict:
    row = db.get(SystemSetting, SETTING_KEY)
    saved = row.value if row is not None and isinstance(row.value, dict) else {}
    return {**DEFAULTS, **{k: v for k, v in saved.items() if k in DEFAULTS}}


def _label(c: Complaint) -> str:
    return c.reference_number or f"draft #{c.id}"


def _age(delta: timedelta) -> str:
    hours = int(delta.total_seconds() // 3600)
    return f"{hours // 24} day(s)" if hours >= 48 else f"{hours} hour(s)"


def alerts(db: Session, principal: Principal, now: datetime | None = None) -> list[Notification]:
    now = now or datetime.now(LOCAL)
    cfg = rules(db)
    out: list[Notification] = []

    def add(kind: str, level: str, c: Complaint, title: str, text: str, since: datetime | None):
        out.append(Notification(
            key=f"{kind}:{c.id}", kind=kind, level=level, title=title, text=text,  # type: ignore[arg-type]
            complaint_id=c.id, reference=c.reference_number, since=since.isoformat() if since else None, read=False,
        ))

    for c in db.scalars(select(Complaint).where(Complaint.status == S.SUBMITTED, Complaint.withdrawn_at.is_(None)).order_by(Complaint.created_at).limit(LIMIT)):
        wait = now - c.created_at
        if wait >= timedelta(hours=cfg["portal_due_hours"]):
            add("portal_overdue", "overdue", c, "Portal submission overdue", f"{_label(c)} has waited {_age(wait)} for the Level 1 check (target {cfg['portal_due_hours']} hours).", c.created_at)
        elif wait >= timedelta(hours=cfg["portal_soon_hours"]):
            add("portal_soon", "soon", c, "Portal submission due soon", f"{_label(c)} has waited {_age(wait)}; the check is due within {cfg['portal_due_hours']} hours.", c.created_at)
    for c in db.scalars(select(Complaint).where(Complaint.status == S.INCOMPLETE).order_by(Complaint.created_at).limit(LIMIT)):
        since = c.paused_since or c.created_at
        if now - since >= timedelta(days=cfg["incomplete_after_days"]):
            add("incomplete_stale", "soon", c, "Incomplete case waiting", f"{_label(c)} has waited {_age(now - since)} for missing details.", since)
    for c in db.scalars(select(Complaint).where(Complaint.status == S.DRAFT).order_by(Complaint.created_at).limit(LIMIT)):
        if now - c.created_at >= timedelta(days=cfg["draft_after_days"]):
            add("draft_stale", "info", c, "Draft left unfinished", f"Draft #{c.id} has been open for {_age(now - c.created_at)}.", c.created_at)
    if cfg["forwarded_overdue"]:
        late = (
            select(Complaint).join(Severity, Severity.id == Complaint.severity_id)
            .where(Complaint.entered_by_user_id == principal.id, cases.overdue(), cases.due_at() < now, Complaint.status != S.CLOSED, Complaint.status != S.REJECTED)
            .order_by(cases.due_at()).limit(LIMIT)
        )
        for c in db.scalars(late):
            add("forwarded_overdue", "overdue", c, "Case you forwarded is past its time target", f"{_label(c)} has passed the target for its current stage.", None)
    out.sort(key=lambda n: (URGENCY[n.level], n.since or ""))
    return out


def listing(db: Session, principal: Principal) -> NotificationList:
    every = alerts(db, principal)
    items = every[:SHOWN]
    read = set(db.scalars(select(NotificationRead.alert_key).where(NotificationRead.user_id == principal.id)))
    for n in items:
        n.read = n.key in read
    unread = sum(n.key not in read for n in every)
    return NotificationList(items=items, unread=unread, total=len(every))


def mark_read(db: Session, principal: Principal, keys: list[str] | None) -> int:
    """Mark the given alerts read, or every current alert when `keys` is None. Safe to repeat: no duplicate rows."""
    current = {n.key for n in alerts(db, principal)}
    wanted = current if keys is None else current & set(keys)
    if wanted:
        db.execute(insert(NotificationRead).values([{"user_id": principal.id, "alert_key": k} for k in sorted(wanted)]).on_conflict_do_nothing())
    db.commit()
    return len(wanted)
