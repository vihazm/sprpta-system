"""A staff member chooses their password with the emailed link (see admin_users_service.send_password_link)."""

from datetime import UTC, datetime

import jwt
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.security import hash_password, matches_password, read_password_link_token
from app.models import AuthSession, User
from app.services import audit_service
from app.services.auth_service import Principal


class LinkInvalid(Exception):
    """The link is wrong, expired, already used, or the account was deactivated."""


def set_password(db: Session, token: str, password: str) -> None:
    try:
        user_id, fingerprint = read_password_link_token(token)
    except (jwt.InvalidTokenError, ValueError):
        raise LinkInvalid from None
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    if user is None or not user.is_active or not matches_password(fingerprint, user.password_hash):
        raise LinkInvalid

    user.password_hash = hash_password(password)
    user.locked_until = None
    user.failed_login_count = 0
    db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC), revoke_reason="password_reset")
    )
    itself = Principal("staff", user.id, user.role.value, user.full_name, user.area_id, 0)
    audit_service.record(db, itself, action="user.password_set", entity_type="users", entity_id=user.id)
    db.commit()
