"""Usage logs for the administrator (UC-AD-05, F-59): who signed in, signed out or failed to sign in, and when.

Separate from the audit trail, which records what was done to cases. Staff names are shown, since the administrator
manages those accounts; a complainant's name is masked, and the last part of every IP address is hidden. The search
only looks at staff names and logins, so complainants cannot be looked up by name here.
"""

import re
from datetime import date, datetime, time, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.roles import UserRole
from app.core.timezone import LOCAL
from app.models import ComplainantAccount, UsageLog, User
from app.schemas.usage_logs import UsagePage, UsageRole, UsageRow
from app.services.admin_dashboard_service import ROLE_NAMES, mask_name

PAGE_SIZE = 25
EVENTS = ("login", "logout", "login_failed")
NOTE = re.compile(r"\((\w+)\)$")  # "POST /api/auth/login (locked)" gives "locked"


def masked_ip(ip) -> str | None:
    if ip is None:
        return None
    text = str(ip)
    if "." in text:
        return text.rsplit(".", 1)[0] + ".x"
    return ":".join(text.split(":")[:3]) + ":…"


def _day_start(day: date) -> datetime:
    return datetime.combine(day, time.min, LOCAL)


def list_usage(
    db: Session,
    *,
    search: str = "",
    role: UsageRole | None = None,
    event: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = 1,
) -> UsagePage:
    conditions = [UsageLog.event_type.in_(EVENTS)]
    if date_from:
        conditions.append(UsageLog.occurred_at >= _day_start(date_from))
    if date_to:
        conditions.append(UsageLog.occurred_at < _day_start(date_to + timedelta(days=1)))  # local days, both included
    if role == "portal":
        conditions.append(UsageLog.account_id.is_not(None))
    elif role:
        conditions.append(User.role == UserRole(role))
    if search:
        conditions.append(
            or_(User.full_name.icontains(search, autoescape=True), User.login.icontains(search, autoescape=True))
        )

    base = select(UsageLog).outerjoin(User, User.id == UsageLog.user_id).where(*conditions)
    per_event = base.with_only_columns(UsageLog.event_type, func.count()).group_by(UsageLog.event_type)
    counts = dict(db.execute(per_event).all())
    if event:
        base = base.where(UsageLog.event_type == event)

    rows = db.execute(
        base.add_columns(User.full_name, User.role, ComplainantAccount.display_name)
        .outerjoin(ComplainantAccount, ComplainantAccount.id == UsageLog.account_id)
        .order_by(UsageLog.id.desc())
        .limit(PAGE_SIZE)
        .offset((page - 1) * PAGE_SIZE)
    ).all()

    items = []
    for log, staff_name, staff_role, portal_name in rows:
        if log.user_id:
            who, role_name = staff_name, ROLE_NAMES[staff_role]
        elif log.account_id:
            who, role_name = mask_name(portal_name or "Portal user"), "Portal"
        else:  # a failed sign-in with an email or phone that matches no account
            who, role_name = "Unknown login", "No account"
        note = NOTE.search(log.resource or "")
        items.append(
            UsageRow(
                id=log.id, occurred_at=log.occurred_at, who=who, role=role_name, event=log.event_type,
                note=note.group(1) if note else None, ip_address=masked_ip(log.ip_address),
            )
        )

    return UsagePage(
        items=items,
        total=counts.get(event, 0) if event else sum(counts.values()),
        page=page,
        page_size=PAGE_SIZE,
        counts={"all": sum(counts.values()), **{e: counts.get(e, 0) for e in EVENTS}},
    )
