"""The category to target mapping."""

from sqlalchemy import select

from app.core.roles import UserRole
from app.models import AuditLog, ComplaintCategory
from tests.conftest import make_user, sign_in, target_id

PATH = "/api/admin/category-targets"


def test_the_admin_sets_which_categories_a_target_may_use(client, db):
    category = ComplaintCategory(name="Overcharging")
    db.add(category)
    db.commit()
    make_user(db, "boss@sprpta.test", UserRole.ADMIN)
    sign_in(client, "boss@sprpta.test")
    conductor = target_id(db, "conductor")

    before = client.get(PATH).json()
    assert [c["name"] for c in before["categories"]] == ["Overcharging"]
    assert all(t["category_ids"] == [] for t in before["targets"])

    saved = client.put(PATH, json={"targets": [{"target_id": conductor, "category_ids": [category.id]}]})
    assert saved.status_code == 200
    assert {t["id"]: t["category_ids"] for t in saved.json()["targets"]}[conductor] == [category.id]
    assert db.scalar(select(AuditLog.action).where(AuditLog.entity_id == conductor)) == "category_targets.update"

    cleared = client.put(PATH, json={"targets": [{"target_id": conductor, "category_ids": []}]})
    assert all(t["category_ids"] == [] for t in cleared.json()["targets"])
    wrong = client.put(PATH, json={"targets": [{"target_id": conductor, "category_ids": [999999]}]})
    assert wrong.status_code == 422


def test_other_roles_are_refused(client, db):
    make_user(db, "office@sprpta.test", UserRole.L1)
    sign_in(client, "office@sprpta.test")
    assert client.get(PATH).status_code == 403
