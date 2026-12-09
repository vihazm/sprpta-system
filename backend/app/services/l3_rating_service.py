"""The ratings screens for Level 3 (UC-L3-06): the ranked list of rated people, and one person's rating with the
complaints and commendations behind it. The formula itself is in rating_service."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.enums import PersonType, RatingBand
from app.models import Person, RatingSnapshot
from app.schemas.l3_ratings import Formula, PersonRating, RatingPage, RatingRow, SnapshotRow
from app.services import l3_appeal_service, rating_service
from app.services.complaint_intake_service import ComplaintError

PAGE_SIZE = 25
HISTORY_ROWS = 10


def list_ratings(db: Session, *, search: str, person_type: PersonType | None, band: RatingBand | None, page: int) -> RatingPage:
    """Everyone rated, the lowest score first (those are the ones that need attention)."""
    r = rating_service.rules(db)
    query, score = rating_service.scores(r)
    if search.strip():
        query = query.where(Person.full_name.icontains(search.strip(), autoescape=True))
    if person_type:
        query = query.where(Person.person_type == person_type)
    if band:
        query = query.where(rating_service.band_condition(score, band, r))
    total = db.scalar(select(func.count()).select_from(query.subquery()))
    rows = db.execute(query.order_by(score, Person.full_name, Person.id).limit(PAGE_SIZE).offset((page - 1) * PAGE_SIZE)).all()
    items = []
    for row in rows:
        s = rating_service.to_score(row, r)
        items.append(
            RatingRow(
                person_id=s.person.id, name=s.person.full_name, person_type=s.person.person_type,
                penalty=float(s.penalty), credits=s.credits, score=float(s.score), band=s.band,
            )
        )
    return RatingPage(items=items, total=total, page=page, page_size=PAGE_SIZE)


def person_rating(db: Session, person_id: int) -> PersonRating:
    r = rating_service.rules(db)
    current = rating_service.score_of(db, person_id, r)
    if current is None:
        raise ComplaintError(404, "not_found", "That person does not have a rating.")
    snapshots = db.scalars(
        select(RatingSnapshot)
        .where(RatingSnapshot.person_id == person_id)
        .order_by(RatingSnapshot.id.desc())
        .limit(HISTORY_ROWS)
    ).all()
    return PersonRating(
        person_id=person_id, name=current.person.full_name, person_type=current.person.person_type,
        staff_number=current.person.staff_number, score=float(current.score), band=current.band,
        penalty=float(current.penalty), credits=current.credits, window_start=r.window_start, window_end=r.window_end,
        formula=Formula(
            penalty_multiplier=r.multiplier, credit_value=r.credit_value, credit_cap=r.credit_cap,
            window_months=r.window_months, formula_version=r.formula_version,
        ),
        history=[
            SnapshotRow(
                computed_at=s.computed_at, score=float(s.score), band=s.band, trigger=s.trigger,
                formula_version=s.formula_version,
            )
            for s in snapshots
        ],
        appeals=l3_appeal_service.appeals_of(db, person_id),
        **rating_service.breakdown(db, person_id, r),
    )
