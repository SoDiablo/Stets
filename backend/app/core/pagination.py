"""List pagination and sorting (contract: `page`, `page_size`, `sort`).

Router:
    def list_categories(page: PageParams = Depends(page_params), sort: str | None = None, ...)

Service / repository:
    statement = apply_sort(select(Category), sort, {"category_name": Category.category_name},
                           default="category_name")
    return paginate(session, statement, page)          # -> Page[Category]

Response: `{"items": [...], "total": 123, "page": 1, "page_size": 20}`.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from fastapi import Query
from pydantic import BaseModel
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.core.errors import ValidationFailedError

# Team policy (proposal P-06, approved): page size 20 by default, at most 100.
DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


@dataclass(frozen=True)
class PageParams:
    page: int = 1
    page_size: int = DEFAULT_PAGE_SIZE

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def page_params(
    page: int = Query(1, ge=1, description="Sayfa numarası (1'den başlar)."),
    page_size: int = Query(
        DEFAULT_PAGE_SIZE,
        ge=1,
        le=MAX_PAGE_SIZE,
        description=f"Sayfa başına kayıt (en fazla {MAX_PAGE_SIZE}).",
    ),
) -> PageParams:
    """FastAPI dependency for the `page` and `page_size` query parameters."""
    return PageParams(page=page, page_size=page_size)


class Page[ItemT](BaseModel):
    items: list[ItemT]
    total: int
    page: int
    page_size: int


def apply_sort(
    statement: Select[Any],
    sort: str | None,
    allowed: Mapping[str, ColumnElement[Any]],
    *,
    default: str,
) -> Select[Any]:
    """Order by `sort` (`name` ascending, `-name` descending); only keys in `allowed`.

    Unknown fields → 400 VALIDATION_ERROR. For a stable order across pages, add the primary key
    as a final `order_by` after calling this function.
    """
    key = sort or default
    descending = key.startswith("-")
    field = key[1:] if descending else key
    if field not in allowed:
        options = ", ".join(sorted(allowed))
        raise ValidationFailedError({"sort": f"Geçersiz sıralama alanı. Seçenekler: {options}."})
    column = allowed[field]
    return statement.order_by(column.desc() if descending else column.asc())


def paginate(session: Session, statement: Select[Any], params: PageParams) -> Page[Any]:
    """Run `statement` for one page and count all matching rows.

    For single-entity selects (`select(Model)`) the items are model instances; otherwise rows.
    """
    count_statement = select(func.count()).select_from(statement.order_by(None).subquery())
    total = session.scalar(count_statement) or 0
    paged = statement.limit(params.page_size).offset(params.offset)
    result = session.execute(paged)
    single = len(statement.column_descriptions) == 1
    items: Sequence[Any] = result.scalars().all() if single else result.all()
    return Page(items=list(items), total=total, page=params.page, page_size=params.page_size)
