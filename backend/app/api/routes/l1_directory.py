"""Driver and conductor directories: /api/l1/directory (office staff only)."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app.api.deps import require_roles
from app.core.enums import PersonType
from app.db.session import get_db
from app.schemas.admin_users import NoNul
from app.schemas.l1_directory import DirectoryPage
from app.services import l1_directory_service as directory


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(
    prefix="/api/l1/directory",
    tags=["l1"],
    dependencies=[Depends(require_roles("l1")), Depends(_no_store)],
)


@router.get("", response_model=DirectoryPage)
def search_directory(
    person_type: Literal["driver", "conductor"],
    search: Annotated[str, NoNul, Query(max_length=100)] = "",
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    db: Session = Depends(get_db),
) -> DirectoryPage:
    return directory.search(db, person_type=PersonType(person_type), term=search, page=page)
