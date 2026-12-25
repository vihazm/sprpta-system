"""Which issue categories may be used with which complaint target (see ComplaintCategoryTarget).

A target with no category ticked allows every category, which is how the system starts: the links are the
client's to approve. Every saved change goes to the audit trail.
"""

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models import ComplaintCategory, ComplaintCategoryTarget, ComplaintTargetType
from app.schemas.admin_category_targets import CategoryOption, CategoryTargets, TargetCategories
from app.services import audit_service
from app.services.auth_service import Principal


class UnknownChoice(Exception):
    """A target or category in the request is not an active one."""


def _active(db: Session) -> tuple[list[ComplaintTargetType], list[ComplaintCategory]]:
    targets = db.scalars(
        select(ComplaintTargetType).where(ComplaintTargetType.is_active).order_by(ComplaintTargetType.sort_order)
    ).all()
    categories = db.scalars(
        select(ComplaintCategory).where(ComplaintCategory.is_active).order_by(ComplaintCategory.name)
    ).all()
    return list(targets), list(categories)


def _linked(db: Session, target_id: int) -> set[int]:
    return set(
        db.scalars(
            select(ComplaintCategoryTarget.category_id).where(ComplaintCategoryTarget.target_type_id == target_id)
        )
    )


def read(db: Session) -> CategoryTargets:
    targets, categories = _active(db)
    shown = {c.id for c in categories}
    return CategoryTargets(
        categories=[CategoryOption(id=c.id, name=c.name) for c in categories],
        targets=[
            TargetCategories(id=t.id, name=t.name, category_ids=sorted(_linked(db, t.id) & shown)) for t in targets
        ],
    )


def save(db: Session, admin: Principal, choices: dict[int, list[int]]) -> CategoryTargets:
    """Set the categories of each target given. Links to switched-off categories are left as they are."""
    targets, categories = _active(db)
    target_ids, category_ids = {t.id for t in targets}, {c.id for c in categories}
    if not set(choices) <= target_ids or any(not set(ids) <= category_ids for ids in choices.values()):
        raise UnknownChoice

    for target_id, ids in choices.items():
        before = _linked(db, target_id) & category_ids
        after = set(ids)
        if before == after:
            continue
        db.execute(
            delete(ComplaintCategoryTarget).where(
                ComplaintCategoryTarget.target_type_id == target_id,
                ComplaintCategoryTarget.category_id.in_(before - after),
            )
        )
        db.add_all(ComplaintCategoryTarget(target_type_id=target_id, category_id=c) for c in after - before)
        audit_service.record(
            db, admin, action="category_targets.update", entity_type="complaint_category_targets",
            entity_id=target_id, details={"before": sorted(before), "after": sorted(after)},
        )
    db.commit()
    return read(db)
