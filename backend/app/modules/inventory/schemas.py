"""Inventory (categories, equipment, stock movements) - request and response schemas (Pydantic).

Owner: Lina (Linassar). Filled by: M2-LIN-02 (categories), M2-LIN-03 (equipment), M2-LIN-04
(stock movements), M2-LIN-06 (list, search, filters).

Field names and shapes follow api-contracts §4; Turkish messages (NFR-09).
"""

from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


def _required_text(value: str) -> str:
    value = " ".join(value.split())
    if not value:
        raise ValueError("Bu alan boş olamaz.")
    return value


def _optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    value = " ".join(value.split())
    return value or None


CategoryName = Annotated[str, Field(min_length=1, max_length=80), AfterValidator(_required_text)]
Description = Annotated[str | None, Field(max_length=255), AfterValidator(_optional_text)]


class CategoryCreate(BaseModel):
    """`POST /categories` (FR-07)."""

    model_config = ConfigDict(extra="forbid")

    category_name: CategoryName
    description: Description = None


class CategoryUpdate(BaseModel):
    """`PATCH /categories/{id}` - partial. The name cannot be cleared; the description is
    cleared with `null`."""

    model_config = ConfigDict(extra="forbid")

    category_name: CategoryName | None = None
    description: Description = None


class CategoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    category_id: int
    category_name: str
    description: str | None
