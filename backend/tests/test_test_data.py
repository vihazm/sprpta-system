import pytest
from sqlalchemy import func, select

from app.models import CaseDecision, Complaint, ComplaintCategory, RatingSnapshot, SyntheticBatch, Vehicle
from app.scripts import test_data
from tests.test_l1_complaints import lists, new_draft  # noqa: F401  (the shared form fixture)


def count(db, model) -> int:
    return db.scalar(select(func.count()).select_from(model))


def test_adds_marked_complaints_and_touches_nothing_else(client, db, lists):  # noqa: F811
    mine = new_draft(client, lists)
    before = (count(db, Vehicle), count(db, ComplaintCategory))

    assert test_data.add(db, 60, seed=1) == 60

    assert count(db, Complaint) == 61
    assert (count(db, Vehicle), count(db, ComplaintCategory)) == before
    assert count(db, CaseDecision) == 0 and count(db, RatingSnapshot) == 0
    batch = db.scalar(select(SyntheticBatch).where(SyntheticBatch.name == test_data.BATCH))
    made = list(db.scalars(select(Complaint).where(Complaint.synthetic_batch_id == batch.id)))
    assert len(made) == 60
    assert all(c.vehicle_id == lists.vehicle.id and c.is_anonymous and c.contact_phone is None for c in made)
    assert db.get(Complaint, mine["id"]).subject == "Charged more than the fare"
    test_data.add(db, 5)  # running it again only adds
    assert count(db, Complaint) == 66


def test_report_counts_what_is_there(db, lists):  # noqa: F811
    test_data.add(db, 10, seed=2)
    found = test_data.report(db)
    assert found["records"]["complaints"] == 10 and found["records"]["of them simulated"] == 10
    assert sum(found["complaints by status"].values()) == 10


@pytest.mark.parametrize("number", [0, test_data.MAX_COUNT + 1])
def test_refuses_an_unreasonable_count(db, lists, number):  # noqa: F811
    with pytest.raises(SystemExit):
        test_data.add(db, number)
