"""Shapes of the Level 1 driver and conductor directories."""

from pydantic import BaseModel


class DirectoryPerson(BaseModel):
    id: int
    full_name: str
    phone: str | None


class DirectoryPage(BaseModel):
    rows: list[DirectoryPerson]
    total: int
    page: int
    page_size: int
