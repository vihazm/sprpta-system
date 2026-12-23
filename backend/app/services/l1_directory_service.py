"""The driver and conductor directories Level 1 searches. Read-only: Admin maintains the people."""

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.enums import PersonType
from app.models import Person
from app.schemas.l1_directory import DirectoryPage, DirectoryPerson

PAGE_SIZE = 20


def _phone_digits(term: str) -> str | None:
    """The part of a typed mobile number to look for. Numbers are stored as +947XXXXXXXX, so 077... is matched too."""
    digits = "".join(term.split()).replace("-", "").removeprefix("+")
    if not digits.isdigit():
        return None
    return digits.removeprefix("0") or digits


def search(db: Session, *, person_type: PersonType, term: str, page: int) -> DirectoryPage:
    conditions = [Person.is_active, Person.person_type == person_type]
    term = term.strip()
    if term:
        matches = Person.full_name.icontains(term, autoescape=True)
        if digits := _phone_digits(term):
            matches = or_(matches, Person.phone.contains(digits, autoescape=True))
        conditions.append(matches)

    total = db.scalar(select(func.count()).select_from(Person).where(*conditions))
    people = db.scalars(
        select(Person)
        .where(*conditions)
        .order_by(Person.full_name, Person.id)
        .limit(PAGE_SIZE)
        .offset((page - 1) * PAGE_SIZE)
    )
    return DirectoryPage(
        rows=[DirectoryPerson(id=p.id, full_name=p.full_name, phone=p.phone) for p in people],
        total=total,
        page=page,
        page_size=PAGE_SIZE,
    )
