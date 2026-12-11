"""Inventory (categories, equipment, stock movements) - database access.

Owner: Lina (Linassar). Filled by: M2-LIN-02 (categories), M2-LIN-03 (equipment), M2-LIN-04
(stock movements), M2-LIN-06 (list, search, filters).

Queries only, no business rules. Only this module's service.py imports it.
No delete function exists: categories, equipment and movements are never deleted (FR-06, BR-15,
team policy P-04).
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.inventory.models import Category


def list_categories(session: Session) -> list[Category]:
    """All categories by name (Turkish collation order)."""
    statement = select(Category).order_by(Category.category_name, Category.category_id)
    return list(session.scalars(statement))


def get_category(
    session: Session, category_id: int, *, for_update: bool = False
) -> Category | None:
    return session.get(Category, category_id, with_for_update=for_update)


def category_name_taken(
    session: Session, name: str, *, except_category_id: int | None = None
) -> bool:
    """Same comparison as the UNIQUE index: the column's utf8mb4_turkish_ci collation, so the
    check ignores case with Turkish rules (`i`/`İ`, `ı`/`I`) and is done in SQL (D-27)."""
    statement = select(Category.category_id).where(Category.category_name == name)
    if except_category_id is not None:
        statement = statement.where(Category.category_id != except_category_id)
    return session.scalar(statement.limit(1)) is not None


def add_category(session: Session, category: Category) -> Category:
    session.add(category)
    session.flush()
    session.refresh(category)
    return category
