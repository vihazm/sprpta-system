"""Settings for the administrator (UC-AD-07, F-61): the time targets and the staff rating constants.

The time targets and the rating weights live on the severities, so the rest of the system (the Overdue flag, the
Level 1 form, the dashboards and statistics) reads a change at once. The other rating constants live in
system_settings under the keys of the Database Structure Document; a key that was never saved has its proposed
default below, so nothing has to be seeded. The staff rating itself is not built yet: it will read rating_constants().
Every saved change goes to the audit trail, and a change to the rating raises the formula version.
"""

from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Severity, SystemSetting
from app.schemas.admin_settings import (
    BandLimits,
    Rating,
    RatingBody,
    Settings,
    TimeTarget,
    TimeTargetsBody,
    Weight,
)
from app.services import audit_service
from app.services.auth_service import Principal

# Proposed defaults (System Flow Document 5.6); the client has not confirmed them.
RATING_DEFAULTS: dict[str, Any] = {
    "penalty_multiplier": 5,
    "credit_value": 2,
    "credit_cap": 10,
    "window_months": 12,
    "partial_factor": 0.5,
    "band_limits": {"excellent": 90, "good": 75, "needs_improvement": 60},
    "formula_version": 1,
}


class SettingsError(Exception):
    """A rule the request breaks; the route turns it into a clean HTTP error."""

    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _severities(db: Session) -> list[Severity]:
    return list(db.scalars(select(Severity).where(Severity.is_active).order_by(Severity.rank)))


def rating_constants(db: Session) -> dict[str, Any]:
    """The rating constants as saved, with the default for any that never was."""
    saved = {
        row.key.removeprefix("rating."): row.value
        for row in db.scalars(select(SystemSetting).where(SystemSetting.key.startswith("rating.")))
    }
    return {name: saved.get(name, default) for name, default in RATING_DEFAULTS.items()}


def get_settings(db: Session) -> Settings:
    severities = _severities(db)
    constants = rating_constants(db)
    return Settings(
        time_targets=[
            TimeTarget(
                severity_id=s.id, name=s.name, forward_days=s.forward_days, decide_days=s.decide_days,
                close_days=s.close_days,
            )
            for s in severities
        ],
        rating=Rating(
            weights=[Weight(severity_id=s.id, name=s.name, weight=float(s.rating_weight)) for s in severities],
            **{**constants, "band_limits": BandLimits(**constants["band_limits"])},
        ),
    )


def _find_severities(db: Session, ids: list[int]) -> dict[int, Severity]:
    if len(set(ids)) != len(ids):
        raise SettingsError(422, "repeated_severity", "Each severity can be given only once.")
    found = {s.id: s for s in _severities(db)}
    if any(i not in found for i in ids):
        raise SettingsError(422, "unknown_severity", "Choose one of the four severities.")
    return found


def save_time_targets(db: Session, admin: Principal, data: TimeTargetsBody) -> Settings:
    """Change the forward-by, decide-by and close-by days. They apply at once, also to open cases."""
    found = _find_severities(db, [t.severity_id for t in data.targets])
    for target in data.targets:
        severity = found[target.severity_id]
        if not target.forward_days <= target.decide_days <= target.close_days:
            raise SettingsError(
                422,
                "targets_out_of_order",
                f"{severity.name}: forward by, decide by and close by must not get shorter.",
            )
        changes = {
            field: {"from": getattr(severity, field), "to": getattr(target, field)}
            for field in ("forward_days", "decide_days", "close_days")
            if getattr(severity, field) != getattr(target, field)
        }
        if not changes:
            continue
        for field, change in changes.items():
            setattr(severity, field, change["to"])
        audit_service.record(
            db, admin, action="settings.time_targets", entity_type="severities", entity_id=severity.id,
            details={"severity": severity.name, "changes": changes},
        )
    db.commit()
    return get_settings(db)


def save_rating(db: Session, admin: Principal, data: RatingBody) -> Settings:
    """Change the rating constants. Any change raises the formula version, so a snapshot shows which rules made it."""
    bands = data.band_limits
    if not bands.excellent > bands.good > bands.needs_improvement:
        raise SettingsError(
            422,
            "bands_out_of_order",
            "The band limits must go down: Excellent above Good, Good above Needs improvement.",
        )
    found = _find_severities(db, [w.severity_id for w in data.weights])

    changes: dict[str, Any] = {}
    for w in data.weights:
        severity = found[w.severity_id]
        weight = Decimal(str(w.weight))
        if severity.rating_weight != weight:
            changes[f"weight.{severity.name}"] = {"from": float(severity.rating_weight), "to": w.weight}
            severity.rating_weight = weight

    current = rating_constants(db)
    for name, value in data.model_dump(exclude={"weights"}).items():
        if current[name] != value:
            changes[name] = {"from": current[name], "to": value}
            db.merge(SystemSetting(key=f"rating.{name}", value=value, updated_by_user_id=admin.id))

    if changes:
        version = current["formula_version"] + 1
        db.merge(SystemSetting(key="rating.formula_version", value=version, updated_by_user_id=admin.id))
        audit_service.record(
            db, admin, action="settings.rating", entity_type="system_settings", entity_id=None,
            details={"formula_version": version, "changes": changes},
        )
    db.commit()
    return get_settings(db)
