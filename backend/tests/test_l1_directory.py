import pytest

from app.core.enums import PersonType
from app.core.roles import UserRole
from app.models import Person
from tests.conftest import make_user, sign_in

URL = "/api/l1/directory"


@pytest.fixture
def people(db, client):
    make_user(db, "office@sprpta.test", UserRole.L1)
    db.add_all(
        [
            Person(full_name="Saman Kumara", person_type=PersonType.DRIVER, phone="+94771234567"),
            Person(full_name="Kasun Silva", person_type=PersonType.DRIVER),
            Person(full_name="Old Driver", person_type=PersonType.DRIVER, is_active=False),
            Person(full_name="Saman Perera", person_type=PersonType.CONDUCTOR, phone="+94712223344"),
        ]
    )
    db.commit()
    sign_in(client, "office@sprpta.test")


def names(client, **params) -> list[str]:
    response = client.get(URL, params=params)
    assert response.status_code == 200, response.text
    return [row["full_name"] for row in response.json()["rows"]]


def test_lists_active_people_of_one_type_only(client, people):
    assert names(client, person_type="driver") == ["Kasun Silva", "Saman Kumara"]
    assert names(client, person_type="conductor") == ["Saman Perera"]


def test_searches_by_name_or_mobile_in_any_usual_form(client, people):
    assert names(client, person_type="driver", search="saman") == ["Saman Kumara"]
    for typed in ("0771234567", "+94771234567", "077 123-4567", "1234567"):
        assert names(client, person_type="driver", search=typed) == ["Saman Kumara"], typed
    assert names(client, person_type="driver", search="%") == []


def test_shows_only_name_and_mobile(client, people):
    row = client.get(URL, params={"person_type": "driver"}).json()["rows"][0]
    assert set(row) == {"id", "full_name", "phone"}


def test_only_level_one_and_only_drivers_and_conductors(client, db, people):
    assert client.get(URL, params={"person_type": "owner"}).status_code == 422
    client.post("/api/auth/logout")
    make_user(db, "chair@sprpta.test", UserRole.L3)
    sign_in(client, "chair@sprpta.test")
    assert client.get(URL, params={"person_type": "driver"}).status_code == 403
