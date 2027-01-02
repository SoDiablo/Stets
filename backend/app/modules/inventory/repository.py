"""Inventory (categories, equipment, stock movements) - database access.

Owner: Lina (Linassar). Filled by: M2-LIN-02 (categories), M2-LIN-03 (equipment), M2-LIN-04
(stock movements), M2-LIN-06 (list, search, filters).

Queries only, no business rules. Only this module's service.py imports it.
No delete function here (see core/deletion.py): used records and movements are never deleted
(FR-06, BR-15, team policy P-04).
"""

from datetime import datetime
from typing import Any

from sqlalchemy import Select, exists, func, or_, select
from sqlalchemy.orm import Session

from app.core.alerts import OPEN_STATUSES
from app.core.models import Alert, AlertType, User
from app.modules.inventory.models import (
    Category,
    Equipment,
    EquipmentStatus,
    MovementType,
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


# `sort` keys of GET /equipment (api-contracts §1: `name`, `-name` …).
EQUIPMENT_SORT_FIELDS: dict[str, Any] = {
    "name": Equipment.name,
    "category": Category.category_name,
    "stock_qty": Equipment.stock_qty,
    "min_stock": Equipment.min_stock,
    "faulty_qty": Equipment.faulty_qty,
    "status": Equipment.status,
}


def equipment_rows_query(
    *,
    q: str | None = None,
    status: EquipmentStatus | None = None,
    category_id: int | None = None,
    track_type: TrackType | None = None,
    stock_state: str | None = None,
    low_stock: bool = False,
) -> Select[Any]:
    """Rows of (Equipment, Category, has_open_low_stock_alert), filtered, without order.

    `q` matches the product name or the category name ("Ürün adı veya kategori ara", design
    reference 9.3) with the columns' utf8mb4_turkish_ci collation, so `i`/`İ` and `ı`/`I` match
    and the comparison runs in SQL (FR-11, D-27). `stock_state` follows D-17: TUKENDI = 0,
    DUSUK = 0 < stock <= minimum, YETERLI = stock > minimum. `low_stock`: what the dashboard
    counts, i.e. SAYIMLI products at or below the minimum, TUKENDI included.
    """
    statement = select(Equipment, Category, _open_low_stock_alert).join(
        Category, Category.category_id == Equipment.category_id
    )
    term = (q or "").strip()
    if term:
        statement = statement.where(
            or_(
                Equipment.name.contains(term, autoescape=True),
                Category.category_name.contains(term, autoescape=True),
            )
        )
    if stock_state == "TUKENDI":
        statement = statement.where(Equipment.stock_qty == 0)
    elif stock_state == "DUSUK":
        statement = statement.where(
            Equipment.stock_qty > 0, Equipment.stock_qty <= Equipment.min_stock
        )
    elif stock_state == "YETERLI":
        statement = statement.where(Equipment.stock_qty > Equipment.min_stock)
    if low_stock:
        statement = statement.where(
            Equipment.track_type == TrackType.SAYIMLI, Equipment.stock_qty <= Equipment.min_stock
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
    """`for_update=True` locks the row (SELECT ... FOR UPDATE) until the transaction ends.

    It also reloads a row read earlier: that copy may be older than the lock.
    """
    return session.get(
        Equipment, equipment_id, with_for_update=for_update, populate_existing=for_update
    )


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


def movement_rows_query(
    *,
    equipment_id: int | None = None,
    movement_type: MovementType | None = None,
    date_from: datetime | None = None,
    date_before: datetime | None = None,
) -> Select[Any]:
    """Rows of (StockMovement, equipment name, unit, user full name), newest first.

    `date_from` (inclusive) and `date_before` (exclusive) are naive UTC instants, so a whole
    local calendar day can be selected; the composite index (equipment_id, movement_date) serves
    the per-product history (NFR-03).
    """
    statement = (
        select(StockMovement, Equipment.name, Equipment.unit, User.full_name)
        .join(Equipment, Equipment.equipment_id == StockMovement.equipment_id)
        .join(User, User.user_id == StockMovement.user_id)
    )
    if equipment_id is not None:
        statement = statement.where(StockMovement.equipment_id == equipment_id)
    if movement_type is not None:
        statement = statement.where(StockMovement.movement_type == movement_type)
    if date_from is not None:
        statement = statement.where(StockMovement.movement_date >= date_from)
    if date_before is not None:
        statement = statement.where(StockMovement.movement_date < date_before)
    return statement.order_by(StockMovement.movement_date.desc(), StockMovement.movement_id.desc())


def get_movement_row(session: Session, movement_id: int) -> Any:
    statement = movement_rows_query().where(StockMovement.movement_id == movement_id)
    return session.execute(statement).one()


# --- Dashboard counts (FR-38, integration-map §2 stats) ------------------------------------------


def active_product_counts(session: Session) -> tuple[int, int, int]:
    """(AKTIF products, Σ stock_qty + faulty_qty of AKTIF products, AKTIF counted products with
    stock_qty <= min_stock). Low stock covers SAYIMLI products only (D-25)."""
    active = Equipment.status == EquipmentStatus.AKTIF
    total, quantity = session.execute(
        select(
            func.count(),
            func.coalesce(func.sum(Equipment.stock_qty + Equipment.faulty_qty), 0),
        ).where(active)
    ).one()
    low = session.scalar(
        select(func.count()).where(
            active,
            Equipment.track_type == TrackType.SAYIMLI,
            Equipment.stock_qty <= Equipment.min_stock,
        )
    )
    return int(total), int(quantity), int(low or 0)
