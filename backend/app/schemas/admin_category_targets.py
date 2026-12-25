"""Request and response shapes of the category to target mapping (admin only)."""

from pydantic import BaseModel, Field

from app.schemas.admin_users import MAX_ID


class CategoryOption(BaseModel):
    id: int
    name: str


class TargetCategories(BaseModel):
    id: int
    name: str
    category_ids: list[int]  # empty means every category is allowed


class CategoryTargets(BaseModel):
    categories: list[CategoryOption]
    targets: list[TargetCategories]


class TargetChoice(BaseModel):
    target_id: int = Field(ge=1, le=MAX_ID)
    category_ids: list[int] = Field(max_length=500)


class CategoryTargetsIn(BaseModel):
    targets: list[TargetChoice] = Field(max_length=50)
