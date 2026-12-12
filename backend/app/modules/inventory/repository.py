"""Inventory (categories, equipment, stock movements) - database access.

Owner: Lina (Linassar). Filled by: M2-LIN-02 (categories), M2-LIN-03 (equipment), M2-LIN-04
(stock movements), M2-LIN-06 (list, search, filters).

Queries only, no business rules. Only this module's service.py imports it.
No delete function exists: categories, equipment and movements are never deleted (FR-06, BR-15,
team policy P-04).
"""

from typing import Any

from sqlalchemy import Select, exists, select
from sqlalchemy.orm import Session

from app.core.alerts import OPEN_STATUSES
from app.core.models import Alert, AlertType
from app.modules.inventory.models import (
    Category,
    Equipment,
    EquipmentStatus,
    StockMovement,
    TrackType,
)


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


# --- Equipment -----------------------------------------------------------------------------------

# True while an open (ACIK or OKUNDU) DUSUK_STOK alert exists for the row's equipment.
_open_low_stock_alert = (
    exists()
    .where(
        Alert.equipment_id == Equipment.equipment_id,
        Alert.alert_type == AlertType.DUSUK_STOK,
        Alert.status.in_(OPEN_STATUSES),
    )
    .label("has_open_low_stock_alert")
)


def equipment_rows_query(
    *,
    status: EquipmentStatus | None = None,
    category_id: int | None = None,
    track_type: TrackType | None = None,
) -> Select[Any]:
    """Rows of (Equipment, Category, has_open_low_stock_alert), filtered, without order."""
    statement = select(Equipment, Category, _open_low_stock_alert).join(
        Category, Category.category_id == Equipment.category_id
    )
    if status is not None:
        statement = statement.where(Equipment.status == status)
    if category_id is not None:
        statement = statement.where(Equipment.category_id == category_id)
    if track_type is not None:
        statement = statement.where(Equipment.track_type == track_type)
    return statement


def get_equipment_row(session: Session, equipment_id: int) -> Any | None:
    """One (Equipment, Category, has_open_low_stock_alert) row, or None."""
    statement = equipment_rows_query().where(Equipment.equipment_id == equipment_id)
    return session.execute(statement).one_or_none()


def get_equipment(
    session: Session, equipment_id: int, *, for_update: bool = False
) -> Equipment | None:
    """`for_update=True` locks the row (SELECT ... FOR UPDATE) until the transaction ends."""
    return session.get(Equipment, equipment_id, with_for_update=for_update)


def serial_no_taken(session: Session, serial_no: str) -> bool:
    """Same comparison as the UNIQUE index on serial_no (column collation, BR-05)."""
    statement = select(Equipment.equipment_id).where(Equipment.serial_no == serial_no)
    return session.scalar(statement.limit(1)) is not None


def add_equipment(session: Session, equipment: Equipment) -> Equipment:
    session.add(equipment)
    session.flush()
    session.refresh(equipment)
    return equipment


# --- Stock movements (insert only, BR-15) --------------------------------------------------------


def add_movement(session: Session, movement: StockMovement) -> StockMovement:
    session.add(movement)
    session.flush()
    return movement
