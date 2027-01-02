"""Inventory (categories, equipment, stock movements) - service layer.

Owner: Lina (Linassar). Filled by: M2-LIN-01 (signatures first, H3), M2-LIN-02..05, M2-LIN-07
(services for consumers, H6).

Business rules live here. Functions other modules call (integration-map §2, binding names):
    get_equipment(session, equipment_id) -> Equipment
    get_available_qty(session, equipment_id) -> int
    assert_assignable(session, equipment_id, qty) -> None
    issue_for_assignment(session, equipment_id, qty, user_id, assignment_id) -> None
    receive_return(session, equipment_id, qty, user_id, assignment_id) -> None
    mark_faulty(session, equipment_id, qty, user_id, fault_id, source) -> None
    restore_from_repair(session, equipment_id, qty, user_id, fault_id) -> None
    scrap(session, equipment_id, qty, user_id, fault_id) -> None

Rules shared by every stock-changing function above (integration-map §2, system-architecture
§4.1-§4.2):
    - runs inside the caller's session and transaction and never commits;
    - locks the equipment row (SELECT ... FOR UPDATE) before reading quantities;
    - writes exactly one stock_movements row and one STOCK_MOVEMENT_CREATED audit entry;
    - runs the low-stock check afterwards (DUSUK_STOK only for SAYIMLI products, D-25);
    - raises ValueError for qty <= 0 (a bug in the caller, not a user error).

Quantity model (D-04): stock_qty = usable units in the warehouse (the available stock);
faulty_qty = units held as faulty, never counted as available (BR-10); assigned units are not
stored here.

[L1] #9 published the signatures (H3). [L3] #11 implemented get_equipment, get_available_qty and
assert_assignable; [L7] #15 implements the stock-changing functions (H6) and the low-stock check
they run.

Other modules import only this file - never repository.py or models.py.
"""

from collections.abc import Collection
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Literal

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core import alerts, audit, deletion
from app.core.audit import AuditAction
from app.core.errors import BusinessRuleError, ConflictError, NotFoundError, ValidationFailedError
from app.core.models import AlertType, User
from app.core.pagination import Page, PageParams, apply_sort, paginate
from app.core.time import local_timezone, utc_now
from app.modules.inventory import repository
from app.modules.inventory.models import (
    Category,
    Equipment,
    EquipmentStatus,
    MovementDirection,
    MovementType,
    StockMovement,
    TrackType,
)
from app.modules.inventory.schemas import (
    CategoryCreate,
    CategoryUpdate,
    EquipmentCreate,
    EquipmentStatusChange,
    EquipmentUpdate,
    StockMovementCreate,
    StockState,
)

FaultySource = Literal["DEPO", "IADE"]

CATEGORY_NOT_FOUND = "Kategori bulunamadı."
CATEGORY_NAME_TAKEN = "Bu adla kayıtlı bir kategori zaten var."
REQUIRED = "Bu alan boş olamaz."

EQUIPMENT_ENTITY = "equipment"
MOVEMENT_ENTITY = "stock_movement"
SERIAL_UNIT = "adet"  # D-12: one row per serial-numbered unit, counted in "adet"
INITIAL_QTY_NOTE = "Başlangıç miktarı"

EQUIPMENT_NOT_FOUND = "Ürün bulunamadı."
SERIAL_REQUIRED = "Seri numaralı ürün için seri numarası zorunludur."
SERIAL_NOT_ALLOWED = "Sayımlı üründe seri numarası girilmez."
SERIAL_TAKEN = "Bu seri numarası başka bir üründe kayıtlı."
SERIAL_MAX_ONE = "Seri numaralı ürünün başlangıç miktarı 0 veya 1 olabilir."
SERIAL_UNIT_ONLY = 'Seri numaralı ürünün birimi "adet" olmalıdır.'
SAME_STATUS = "Ürün zaten bu durumda."
SCRAPPED_STATUS_LOCKED = "Hurdaya ayrılmış ürünün durumu değiştirilemez."
# D-26 (integration-map §2 assert_assignable).
PASSIVE_NOT_ASSIGNABLE = "Pasif ürün zimmetlenemez."
SCRAPPED_NOT_ASSIGNABLE = "Hurdaya ayrılmış ürün zimmetlenemez."
SERIAL_ASSIGN_ONE = "Seri numaralı ürün yalnız 1 adet olarak zimmetlenebilir."
NOT_ENOUGH_STOCK = "Zimmet miktarı kullanılabilir stoktan fazla olamaz."
# Stock movements (FR-08 … FR-10, BR-01, D-04, P-07).
NEGATIVE_STOCK = "Mevcut stoktan fazla çıkış yapılamaz."
PASSIVE_NO_EXIT = "Pasif üründen stok çıkışı yapılamaz."
SERIAL_STOCK_MAX_ONE = "Seri numaralı üründe stok 0 veya 1 olabilir."
DIRECTION_REQUIRED = "Düzeltme için yön seçin (artır veya azalt)."
DIRECTION_NOT_ALLOWED = "Yön yalnız stok düzeltmesinde seçilir."
CORRECTION_NOTE_REQUIRED = "Düzeltme için açıklama zorunludur."
DATE_RANGE_INVALID = "Bitiş tarihi başlangıç tarihinden önce olamaz."
# Services for assignments and faults ([L7] #15, integration-map §2).
FAULTY_MORE_THAN_STOCK = "Arızalı miktar depodaki kullanılabilir stoktan fazla olamaz."
MORE_THAN_FAULTY = "Miktar arızalı stoktan fazla olamaz."
# FR-12 message format (Lina.md §B6): "Futbol Topu stok seviyesi kritik (8/10)."
LOW_STOCK_MESSAGE = "{name} stok seviyesi kritik ({stock}/{minimum})."


# --- Safe delete (#178) ---------------------------------------------------------------------------


def _moved_again(session: Session, equipment_ids: Collection[int]) -> set[int]:
    """Products with more than the opening movement, whatever its note says."""
    column = StockMovement.equipment_id
    statement = (
        sa.select(column)
        .where(column.in_(equipment_ids))
        .group_by(column)
        .having(sa.func.count() > 1)
    )
    return set(session.scalars(statement))


deletion.register(deletion.Kind.CATEGORY, deletion.Rule(Category, "category", name="category_name"))
deletion.register(
    deletion.Kind.EQUIPMENT,
    deletion.Rule(
        Equipment,
        EQUIPMENT_ENTITY,
        creation=frozenset({AuditAction.EQUIPMENT_CREATED}),
        used=_moved_again,
        created_with={
            "stock_movements": lambda table: sa.and_(
                table.c.movement_type == MovementType.GIRIS, table.c.note == INITIAL_QTY_NOTE
            ),
            # Raised and resolved by the system from the stock.
            "alerts": lambda table: table.c.alert_type == AlertType.DUSUK_STOK,
        },
    ),
)


# --- Categories (FR-07) --------------------------------------------------------------------------
# Every product has exactly one category. Only a category without products can be deleted (#178).
# Names are unique ignoring case with Turkish rules (team policy P-07, D-27); the check runs in
# SQL on the collated column and the UNIQUE index is the second guard (409 CONFLICT either way).


def list_categories(session: Session) -> list[Category]:
    return repository.list_categories(session)


def _category_or_404(session: Session, category_id: int, *, for_update: bool = False) -> Category:
    category = repository.get_category(session, category_id, for_update=for_update)
    if category is None:
        raise NotFoundError(CATEGORY_NOT_FOUND)
    return category


def _ensure_category_name_free(
    session: Session, name: str, except_category_id: int | None = None
) -> None:
    if repository.category_name_taken(session, name, except_category_id=except_category_id):
        raise ConflictError(
            CATEGORY_NAME_TAKEN, details={"fields": {"category_name": CATEGORY_NAME_TAKEN}}
        )


def create_category(session: Session, data: CategoryCreate) -> Category:
    _ensure_category_name_free(session, data.category_name)
    category = repository.add_category(session, Category(**data.model_dump()))
    session.commit()
    return category


def update_category(session: Session, category_id: int, data: CategoryUpdate) -> Category:
    """Only the fields that are sent change; the name cannot be cleared."""
    category = _category_or_404(session, category_id, for_update=True)
    sent = data.model_dump(include=data.model_fields_set)
    if "category_name" in sent and sent["category_name"] is None:
        raise ValidationFailedError({"category_name": REQUIRED})
    if "category_name" in sent and sent["category_name"] != category.category_name:
        _ensure_category_name_free(
            session, sent["category_name"], except_category_id=category.category_id
        )
    for field, value in sent.items():
        setattr(category, field, value)
    session.commit()
    return category


# --- Equipment (FR-06, BR-02, BR-05, D-12) -------------------------------------------------------
# A product is counted (SAYIMLI: no serial number) or one serial-numbered unit (SERINO: unique
# serial number, unit "adet", 0 or 1 in stock). A used product is never deleted: it is made PASIF
# and can be activated again. Editing never changes stock (FR-06); stock changes only through
# movements, each with its audit row.


def stock_state(equipment: Equipment) -> StockState:
    """D-17: Tükendi at 0, Düşük Stok when 0 < stock <= minimum, otherwise Yeterli."""
    if equipment.stock_qty == 0:
        return StockState.TUKENDI
    if equipment.stock_qty <= equipment.min_stock:
        return StockState.DUSUK
    return StockState.YETERLI


def _equipment_out(equipment: Equipment, category: Category, has_alert: bool) -> dict[str, Any]:
    return {
        "equipment_id": equipment.equipment_id,
        "name": equipment.name,
        "category": {
            "category_id": category.category_id,
            "category_name": category.category_name,
        },
        "track_type": equipment.track_type,
        "serial_no": equipment.serial_no,
        "unit": equipment.unit,
        "stock_qty": equipment.stock_qty,
        "min_stock": equipment.min_stock,
        "faulty_qty": equipment.faulty_qty,
        "stock_state": stock_state(equipment),
        "status": equipment.status,
        "has_open_low_stock_alert": bool(has_alert),
    }


def list_equipment(
    session: Session,
    params: PageParams,
    *,
    q: str | None = None,
    status: EquipmentStatus | None = None,
    category_id: int | None = None,
    track_type: TrackType | None = None,
    stock_state: StockState | None = None,
    low_stock: bool = False,
    sort: str | None = None,
) -> Page[Any]:
    """FR-11: products searched by name or category (Turkish case rules, in SQL) and filtered
    by category, stock state, status and track type; filters combine. Sorted by `sort`
    (default name, Turkish collation order); the id keeps the order stable across pages."""
    statement = repository.equipment_rows_query(
        q=q,
        status=status,
        category_id=category_id,
        track_type=track_type,
        stock_state=stock_state.value if stock_state is not None else None,
        low_stock=low_stock,
    )
    statement = apply_sort(
        statement, sort, repository.EQUIPMENT_SORT_FIELDS, default="name"
    ).order_by(Equipment.equipment_id)
    rows = paginate(session, statement, params)
    items = [_equipment_out(*row) for row in rows.items]
    return Page(items=items, total=rows.total, page=rows.page, page_size=rows.page_size)


def get_equipment_detail(session: Session, equipment_id: int) -> dict[str, Any]:
    row = repository.get_equipment_row(session, equipment_id)
    if row is None:
        raise NotFoundError(EQUIPMENT_NOT_FOUND)
    return _equipment_out(*row)


def _existing_category(session: Session, category_id: int) -> Category:
    """A category id sent in a form must exist; otherwise the field is invalid (400)."""
    category = repository.get_category(session, category_id)
    if category is None:
        raise ValidationFailedError({"category_id": CATEGORY_NOT_FOUND})
    return category


def _check_serial_rules(session: Session, data: EquipmentCreate) -> None:
    """D-12 and BR-05, each error on its own field."""
    if data.track_type == TrackType.SAYIMLI:
        if data.serial_no is not None:
            raise ValidationFailedError({"serial_no": SERIAL_NOT_ALLOWED})
        return
    errors: dict[str, str] = {}
    if data.serial_no is None:
        errors["serial_no"] = SERIAL_REQUIRED
    if data.unit != SERIAL_UNIT:
        errors["unit"] = SERIAL_UNIT_ONLY
    if (data.initial_qty or 0) > 1:
        errors["initial_qty"] = SERIAL_MAX_ONE
    if errors:
        raise ValidationFailedError(errors)
    if repository.serial_no_taken(session, data.serial_no):
        raise ConflictError(SERIAL_TAKEN, details={"fields": {"serial_no": SERIAL_TAKEN}})


def _record_movement(
    session: Session,
    equipment: Equipment,
    movement_type: MovementType,
    quantity: int,
    user_id: int,
    note: str | None = None,
    direction: MovementDirection | None = None,
    *,
    assignment_id: int | None = None,
    fault_id: int | None = None,
) -> StockMovement:
    """One movement row and its audit entry, in the caller's transaction (FR-08, FR-42).
    `assignment_id` / `fault_id` are the optional references of D-04 / D-31."""
    movement = repository.add_movement(
        session,
        StockMovement(
            equipment_id=equipment.equipment_id,
            user_id=user_id,
            movement_type=movement_type,
            direction=direction,
            quantity=quantity,
            movement_date=utc_now(),
            note=note,
            assignment_id=assignment_id,
            fault_id=fault_id,
        ),
    )
    details: dict[str, Any] = {
        "equipment_id": equipment.equipment_id,
        "movement_type": movement_type,
        "quantity": quantity,
    }
    if direction is not None:
        details["direction"] = direction
    if assignment_id is not None:
        details["assignment_id"] = assignment_id
    if fault_id is not None:
        details["fault_id"] = fault_id
    audit.log(
        session,
        user_id,
        AuditAction.STOCK_MOVEMENT_CREATED,
        MOVEMENT_ENTITY,
        movement.movement_id,
        details,
    )
    return movement


def create_equipment(session: Session, actor: User, data: EquipmentCreate) -> dict[str, Any]:
    """FR-06: a new AKTIF product. A positive initial quantity becomes a GIRIS movement in the
    same transaction, so stock_qty always equals the recorded movements (D-04)."""
    _existing_category(session, data.category_id)
    _check_serial_rules(session, data)

    equipment = repository.add_equipment(
        session,
        Equipment(
            category_id=data.category_id,
            name=data.name,
            track_type=data.track_type,
            serial_no=data.serial_no,
            unit=data.unit,
            min_stock=data.min_stock,
            stock_qty=0,
            faulty_qty=0,
            status=EquipmentStatus.AKTIF,
        ),
    )
    audit.log(
        session,
        actor.user_id,
        AuditAction.EQUIPMENT_CREATED,
        EQUIPMENT_ENTITY,
        equipment.equipment_id,
        {
            "name": equipment.name,
            "category_id": equipment.category_id,
            "track_type": equipment.track_type,
            "serial_no": equipment.serial_no,
            "min_stock": equipment.min_stock,
            "initial_qty": data.initial_qty or 0,
        },
    )
    if data.initial_qty:
        _record_movement(
            session,
            equipment,
            MovementType.GIRIS,
            data.initial_qty,
            actor.user_id,
            INITIAL_QTY_NOTE,
        )
        equipment.stock_qty += data.initial_qty
        session.flush()
    # [L5] #13: a counted product created at or below its minimum (also 0 <= 0, D-25) gets its
    # DUSUK_STOK alert at once (agreed with Lina; BR-02 "stok <= minimum ise uyarı üretilir").
    # A new product had no earlier state, so it counts as entering low stock. The row is new and
    # visible only to this transaction, so no lock is needed.
    _check_low_stock(session, equipment, was_low=False)
    session.commit()
    return get_equipment_detail(session, equipment.equipment_id)


def update_equipment(
    session: Session, actor: User, equipment_id: int, data: EquipmentUpdate
) -> dict[str, Any]:
    """FR-06: name, category, unit and minimum stock; only the fields that are sent change.
    The stock is never changed here, and the track type and serial number are fixed (D-12)."""
    equipment = repository.get_equipment(session, equipment_id, for_update=True)
    if equipment is None:
        raise NotFoundError(EQUIPMENT_NOT_FOUND)
    sent = data.model_dump(include=data.model_fields_set)

    cleared = [field for field, value in sent.items() if value is None]
    if cleared:
        raise ValidationFailedError(dict.fromkeys(cleared, REQUIRED))
    if "category_id" in sent and sent["category_id"] != equipment.category_id:
        _existing_category(session, sent["category_id"])
    if equipment.track_type == TrackType.SERINO and "unit" in sent and sent["unit"] != SERIAL_UNIT:
        raise ValidationFailedError({"unit": SERIAL_UNIT_ONLY})

    changes = {
        field: {"old": getattr(equipment, field), "new": value}
        for field, value in sent.items()
        if getattr(equipment, field) != value
    }
    was_low = _is_low(equipment)  # before the new minimum, read under the row lock
    for field, change in changes.items():
        setattr(equipment, field, change["new"])
    if changes:
        audit.log(
            session,
            actor.user_id,
            AuditAction.EQUIPMENT_UPDATED,
            EQUIPMENT_ENTITY,
            equipment_id,
            changes,
        )
    if "min_stock" in changes:
        # [L5] #13, FR-14: raising the minimum to or above the stock raises the alert, lowering it
        # below the stock resolves it. The row is locked above (FOR UPDATE).
        session.flush()
        _check_low_stock(session, equipment, was_low=was_low)
    session.commit()
    return get_equipment_detail(session, equipment_id)


def change_equipment_status(
    session: Session, actor: User, equipment_id: int, data: EquipmentStatusChange
) -> dict[str, Any]:
    """FR-06: make a product passive (it can no longer be assigned) or active again.
    A scrapped (HURDA) unit stays scrapped (BR-14)."""
    equipment = repository.get_equipment(session, equipment_id, for_update=True)
    if equipment is None:
        raise NotFoundError(EQUIPMENT_NOT_FOUND)
    if equipment.status == EquipmentStatus.HURDA:
        raise BusinessRuleError("BR-14", SCRAPPED_STATUS_LOCKED)
    if equipment.status == data.status:
        raise ValidationFailedError({"status": SAME_STATUS})

    old_status = equipment.status
    equipment.status = data.status
    audit.log(
        session,
        actor.user_id,
        AuditAction.EQUIPMENT_STATUS_CHANGED,
        EQUIPMENT_ENTITY,
        equipment_id,
        {"old": old_status, "new": data.status},
    )
    session.commit()
    return get_equipment_detail(session, equipment_id)


# --- Stock movements (FR-08, FR-09, FR-10, BR-01, D-04) ------------------------------------------
# Giriş, Çıkış and Düzeltme are entered by the Depo Sorumlusu. The equipment row is locked
# (SELECT ... FOR UPDATE) before the quantity is read, so two withdrawals at the same moment run
# one after the other and the second sees the first one's result (BR-01). The movement row, the
# new stock and the audit row are written in one transaction (FR-09).


def _movement_out(row: Any) -> dict[str, Any]:
    movement, equipment_name, unit, user_name = row
    return {
        "movement_id": movement.movement_id,
        "equipment_id": movement.equipment_id,
        "equipment_name": equipment_name,
        "unit": unit,
        "movement_type": movement.movement_type,
        "direction": movement.direction,
        "quantity": movement.quantity,
        "movement_date": movement.movement_date,
        "user_id": movement.user_id,
        "user_name": user_name,
        "note": movement.note,
        "assignment_id": movement.assignment_id,
        "fault_id": movement.fault_id,
    }


def _check_manual_movement(data: StockMovementCreate) -> None:
    """D-04: `direction` only (and always) for DUZELTME; P-07: a DUZELTME needs a note."""
    errors: dict[str, str] = {}
    if data.movement_type == MovementType.DUZELTME:
        if data.direction is None:
            errors["direction"] = DIRECTION_REQUIRED
        if data.note is None:
            errors["note"] = CORRECTION_NOTE_REQUIRED
    elif data.direction is not None:
        errors["direction"] = DIRECTION_NOT_ALLOWED
    if errors:
        raise ValidationFailedError(errors)


def _stock_change(data: StockMovementCreate) -> int:
    """Signed change of stock_qty (D-04 table): +n entry, -n exit, ±n correction."""
    if data.movement_type == MovementType.GIRIS:
        return data.quantity
    if data.movement_type == MovementType.CIKIS:
        return -data.quantity
    return data.quantity if data.direction == MovementDirection.ARTI else -data.quantity


def create_stock_movement(
    session: Session, actor: User, data: StockMovementCreate
) -> dict[str, Any]:
    """FR-08 … FR-10: one Giriş, Çıkış or Düzeltme and the matching stock change, committed
    together. Rules, in order: the product exists; a passive product allows no exit (FR-06);
    stock never goes below 0 (BR-01); a serial unit holds 0 or 1 (D-12)."""
    _check_manual_movement(data)
    equipment = repository.get_equipment(session, data.equipment_id, for_update=True)
    if equipment is None:
        raise ValidationFailedError({"equipment_id": EQUIPMENT_NOT_FOUND})
    if data.movement_type == MovementType.CIKIS and equipment.status == EquipmentStatus.PASIF:
        raise BusinessRuleError("FR-06", PASSIVE_NO_EXIT)

    change = _stock_change(data)
    new_stock = equipment.stock_qty + change
    if new_stock < 0:
        raise BusinessRuleError(
            "BR-01",
            NEGATIVE_STOCK,
            {"available": equipment.stock_qty, "requested": data.quantity},
        )
    if equipment.track_type == TrackType.SERINO and new_stock > 1:
        raise BusinessRuleError("BR-05", SERIAL_STOCK_MAX_ONE, {"available": equipment.stock_qty})

    was_low = _is_low(equipment)  # before the movement, read under the row lock
    movement = _record_movement(
        session,
        equipment,
        data.movement_type,
        data.quantity,
        actor.user_id,
        data.note,
        data.direction,
    )
    equipment.stock_qty = new_stock
    session.flush()
    # [L5] #13: same low-stock check as the services in [L7], under the same row lock, in the
    # same transaction as the movement (FR-12, FR-14, FR-15, BR-03).
    _check_low_stock(session, equipment, was_low=was_low)
    session.commit()
    return {
        "movement": _movement_out(repository.get_movement_row(session, movement.movement_id)),
        "equipment": get_equipment_detail(session, equipment.equipment_id),
    }


def _local_day_range(
    date_from: date | None, date_to: date | None
) -> tuple[datetime | None, datetime | None]:
    """Whole calendar days in Europe/Istanbul as naive-UTC bounds [start, end)."""
    if date_from is not None and date_to is not None and date_to < date_from:
        raise ValidationFailedError({"date_to": DATE_RANGE_INVALID})

    def utc_midnight(day: date) -> datetime:
        local = datetime.combine(day, time.min, tzinfo=local_timezone())
        return local.astimezone(UTC).replace(tzinfo=None)

    start = utc_midnight(date_from) if date_from is not None else None
    end = utc_midnight(date_to + timedelta(days=1)) if date_to is not None else None
    return start, end


def list_movements(
    session: Session,
    params: PageParams,
    *,
    equipment_id: int | None = None,
    movement_type: MovementType | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> Page[Any]:
    """FR-08: movement history, newest first, for all products or one."""
    start, end = _local_day_range(date_from, date_to)
    statement = repository.movement_rows_query(
        equipment_id=equipment_id, movement_type=movement_type, date_from=start, date_before=end
    )
    rows = paginate(session, statement, params)
    items = [_movement_out(row) for row in rows.items]
    return Page(items=items, total=rows.total, page=rows.page, page_size=rows.page_size)


def list_equipment_movements(
    session: Session,
    equipment_id: int,
    params: PageParams,
    *,
    movement_type: MovementType | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
) -> Page[Any]:
    """FR-08: the history of one product (404 for an unknown product)."""
    get_equipment(session, equipment_id)
    return list_movements(
        session,
        params,
        equipment_id=equipment_id,
        movement_type=movement_type,
        date_from=date_from,
        date_to=date_to,
    )


# --- Dashboard provider (FR-38, integration-map §2) ----------------------------------------------


def stats(session: Session) -> dict[str, int]:
    """Counts for the dashboard (read only; never assigned quantities).

    Returns:
        total_products: AKTIF products.
        warehouse_and_faulty_qty: Σ(stock_qty + faulty_qty) of AKTIF products; the dashboard
            adds the quantity out on assignments to show the total quantity (D-15).
        low_stock_products: AKTIF counted (SAYIMLI) products with stock_qty <= min_stock (FR-12,
            D-25: serial units never count as low stock).

    Called by: dashboard (Kusai), `GET /dashboard/summary`.
    """
    total, quantity, low = repository.active_product_counts(session)
    return {
        "total_products": total,
        "warehouse_and_faulty_qty": quantity,
        "low_stock_products": low,
    }


# --- Low-stock check (FR-12, FR-14, FR-15, BR-03, D-25) ------------------------------------------
# Private to this module, not a contract (Plan M2-LIN-05). It runs after every stock change made
# for assignments and faults ([L7] #15) and after manual movements, product creation and
# min-stock edits ([L5] #13).


def _is_low(equipment: Equipment) -> bool:
    """FR-12 / BR-02 / D-25: at or below the minimum, also 0 <= 0."""
    return equipment.stock_qty <= equipment.min_stock


def _check_low_stock(session: Session, equipment: Equipment, *, was_low: bool) -> None:
    """Raise DUSUK_STOK when a counted product *becomes* low, resolve it when it is above the
    minimum. Only counted (SAYIMLI) products; serial units never raise or resolve it (D-25).

    `was_low` is the state before the change, read from the equipment row the caller has locked
    (SELECT ... FOR UPDATE), so it is the latest committed state, not an old snapshot. Parallel
    changes of one product therefore come here one after the other and only the one that crosses
    the minimum raises the alert (FR-15, BR-03); a product that stays low raises nothing. This
    needs no extra query or lock on `alerts` (a locking read there took gap locks and let two
    *different* products deadlock). `alerts.raise_alert` keeps its own duplicate check as the
    second guard.

    Trade-off (agreed with Lina, option A): a product that was already low *without* an open
    alert (data from before [L5]) gets its alert at its next drop into low stock, not on a change
    that keeps it low. Creation (`was_low=False`) and min-stock edits still check the new state."""
    if equipment.track_type != TrackType.SAYIMLI:
        return
    if _is_low(equipment):
        if was_low:
            return
        alerts.raise_alert(
            session,
            AlertType.DUSUK_STOK,
            LOW_STOCK_MESSAGE.format(
                name=equipment.name, stock=equipment.stock_qty, minimum=equipment.min_stock
            ),
            equipment_id=equipment.equipment_id,
        )
    else:
        alerts.resolve_alerts(session, AlertType.DUSUK_STOK, equipment_id=equipment.equipment_id)


# --- Shared steps of the functions other modules call ([L7] #15) ---------------------------------


def _locked_equipment(session: Session, equipment_id: int, qty: int) -> Equipment:
    """Validate the quantity and lock the equipment row (SELECT ... FOR UPDATE) in the caller's
    transaction. A non-positive quantity is a programming error of the caller."""
    if qty <= 0:
        raise ValueError(f"qty must be greater than 0, got {qty}")
    equipment = repository.get_equipment(session, equipment_id, for_update=True)
    if equipment is None:
        raise NotFoundError(EQUIPMENT_NOT_FOUND)
    return equipment


def _finish_change(session: Session, equipment: Equipment, was_low: bool) -> None:
    """Write the new quantities, run the low-stock check; never commit (the caller does)."""
    session.flush()
    _check_low_stock(session, equipment, was_low=was_low)


# --- Functions other modules call (H3) -----------------------------------------------------------


def get_equipment(session: Session, equipment_id: int) -> Equipment:
    """Return one equipment row (read only).

    Args:
        session: the caller's database session.
        equipment_id: the equipment to read.

    Returns:
        The Equipment row, whatever its status (AKTIF, PASIF or HURDA).

    Raises:
        NotFoundError (404): no equipment with this id.

    Called by: all modules (e.g. facilities for fault and maintenance forms).
    """
    equipment = repository.get_equipment(session, equipment_id)
    if equipment is None:
        raise NotFoundError(EQUIPMENT_NOT_FOUND)
    return equipment


def get_available_qty(session: Session, equipment_id: int) -> int:
    """Return the quantity that can be assigned now: `stock_qty` (read only).

    Faulty units (`faulty_qty`) are never included (BR-10, D-04).

    Args:
        session: the caller's database session.
        equipment_id: the equipment to read.

    Returns:
        The equipment's stock_qty (0 or more; 0 or 1 for a SERINO unit, D-12).

    Raises:
        NotFoundError (404): no equipment with this id.

    Called by: assignments (Hussam).
    """
    return get_equipment(session, equipment_id).stock_qty


def assert_assignable(session: Session, equipment_id: int, qty: int) -> None:
    """Check that `qty` units of the equipment may be assigned; return None if they may.

    Locks the equipment row until the caller's transaction ends, so the answer stays true. It must
    run before the assignment is inserted: two inserts first and the locks after would deadlock.

    The checks run in this order and the first failing one is raised (D-26):

    1. status PASIF  -> BusinessRuleError rule "FR-06", "Pasif ürün zimmetlenemez."
    2. status HURDA  -> BusinessRuleError rule "BR-14", "Hurdaya ayrılmış ürün zimmetlenemez."
    3. SERINO and qty != 1 -> BusinessRuleError rule "BR-05".
    4. qty > stock_qty -> BusinessRuleError rule "BR-04"; faulty units are never counted (BR-10).

    Every BusinessRuleError becomes 409 BUSINESS_RULE with the rule id. Whether a SERINO unit
    already has an open assignment is checked by the assignments module itself
    (open_assignment_exists_for_unit), because inventory never imports assignments.

    Args:
        session: the caller's database session.
        equipment_id: the equipment to assign.
        qty: the requested quantity (> 0).

    Raises:
        NotFoundError (404): no equipment with this id.
        BusinessRuleError (409): rule FR-06, BR-14, BR-05 or BR-04 as listed above.

    Called by: assignments (Hussam) before creating an assignment (flow F1).
    """
    equipment = repository.get_equipment(session, equipment_id, for_update=True)
    if equipment is None:
        raise NotFoundError(EQUIPMENT_NOT_FOUND)
    if equipment.status == EquipmentStatus.PASIF:
        raise BusinessRuleError("FR-06", PASSIVE_NOT_ASSIGNABLE)
    if equipment.status == EquipmentStatus.HURDA:
        raise BusinessRuleError("BR-14", SCRAPPED_NOT_ASSIGNABLE)
    if equipment.track_type == TrackType.SERINO and qty != 1:
        raise BusinessRuleError("BR-05", SERIAL_ASSIGN_ONE, {"requested": qty})
    if qty > equipment.stock_qty:
        raise BusinessRuleError(
            "BR-04", NOT_ENOUGH_STOCK, {"available": equipment.stock_qty, "requested": qty}
        )


def issue_for_assignment(
    session: Session, equipment_id: int, qty: int, user_id: int, assignment_id: int
) -> None:
    """Take `qty` units out of the warehouse for a new assignment (FR-18).

    Effect (D-04): stock_qty -= qty; one ZIMMET movement that stores assignment_id; audit
    STOCK_MOVEMENT_CREATED; low-stock check (may raise DUSUK_STOK). Locks the equipment row and
    never commits.

    Args:
        session: the caller's database session (the assignment's transaction).
        equipment_id: the equipment being assigned.
        qty: units handed out (> 0).
        user_id: the user who performs the assignment (movement author).
        assignment_id: the new assignment, stored on the movement for traceability.

    Raises:
        NotFoundError (404): no equipment with this id.
        BusinessRuleError (409) rule "BR-04": qty > stock_qty (stock never goes negative, BR-01).

    Called by: assignments (Hussam), flow F1.
    """
    equipment = _locked_equipment(session, equipment_id, qty)
    was_low = _is_low(equipment)  # state before the change, read under the row lock
    if qty > equipment.stock_qty:
        raise BusinessRuleError(
            "BR-04", NOT_ENOUGH_STOCK, {"available": equipment.stock_qty, "requested": qty}
        )
    _record_movement(
        session, equipment, MovementType.ZIMMET, qty, user_id, assignment_id=assignment_id
    )
    equipment.stock_qty -= qty
    _finish_change(session, equipment, was_low)


def receive_return(
    session: Session, equipment_id: int, qty: int, user_id: int, assignment_id: int
) -> None:
    """Put `qty` units returned in good condition (SAĞLAM) back into stock (FR-20).

    Effect (D-04): stock_qty += qty; one IADE movement that stores assignment_id; audit
    STOCK_MOVEMENT_CREATED; low-stock check (may resolve DUSUK_STOK, FR-14). Locks the equipment
    row and never commits. Damaged (HASARLI) returns do not come here - they go through
    faults.create_fault_from_return -> mark_faulty(source="IADE"); lost (KAYIP) returns change
    no stock (D-20).

    Args:
        session: the caller's database session (the return's transaction).
        equipment_id: the returned equipment.
        qty: units returned SAĞLAM (> 0).
        user_id: the user who receives the return (movement author).
        assignment_id: the assignment the units come from, stored on the movement.

    Raises:
        NotFoundError (404): no equipment with this id.
        BusinessRuleError (409) rule "BR-05": a serial unit would hold more than 1 (D-12).

    Called by: assignments (Hussam), flow F2.
    """
    equipment = _locked_equipment(session, equipment_id, qty)
    was_low = _is_low(equipment)  # state before the change, read under the row lock
    if equipment.track_type == TrackType.SERINO and equipment.stock_qty + qty > 1:
        raise BusinessRuleError("BR-05", SERIAL_STOCK_MAX_ONE, {"available": equipment.stock_qty})
    _record_movement(
        session, equipment, MovementType.IADE, qty, user_id, assignment_id=assignment_id
    )
    equipment.stock_qty += qty
    _finish_change(session, equipment, was_low)


def mark_faulty(
    session: Session,
    equipment_id: int,
    qty: int,
    user_id: int,
    fault_id: int,
    source: FaultySource,
) -> None:
    """Move `qty` units to faulty stock for a fault report (FR-35, BR-08, BR-10).

    Effect (D-04), always one ARIZA movement that stores fault_id (D-31):
        source="DEPO" (fault on warehouse stock): stock_qty -= qty, faulty_qty += qty.
        source="IADE" (damaged return): faulty_qty += qty only - the units already left
        stock_qty when they were assigned.
    Then audit STOCK_MOVEMENT_CREATED and the low-stock check. Locks the equipment row and never
    commits.

    Args:
        session: the caller's database session (the fault's transaction).
        equipment_id: the faulty equipment.
        qty: faulty units (> 0); the fault's affected_qty.
        user_id: the user who reports the fault (movement author).
        fault_id: the fault report, stored on the movement.
        source: "DEPO" or "IADE" as described above.

    Raises:
        NotFoundError (404): no equipment with this id.
        BusinessRuleError (409) rule "BR-01": source="DEPO" and qty > stock_qty.

    Called by: facilities/faults (Hilana) - directly for warehouse faults (flow F3) and inside
    create_fault_from_return for damaged returns (flow F2).
    """
    if source not in ("DEPO", "IADE"):
        raise ValueError(f'source must be "DEPO" or "IADE", got {source!r}')
    equipment = _locked_equipment(session, equipment_id, qty)
    was_low = _is_low(equipment)  # state before the change, read under the row lock
    if source == "DEPO" and qty > equipment.stock_qty:
        raise BusinessRuleError(
            "BR-01", FAULTY_MORE_THAN_STOCK, {"available": equipment.stock_qty, "requested": qty}
        )
    # D-31: every ARIZA movement stores its fault; a damaged return is traced through
    # assignment_returns.fault_id, so no assignment_id is needed here.
    _record_movement(session, equipment, MovementType.ARIZA, qty, user_id, fault_id=fault_id)
    if source == "DEPO":
        equipment.stock_qty -= qty
    equipment.faulty_qty += qty
    _finish_change(session, equipment, was_low)


def restore_from_repair(
    session: Session, equipment_id: int, qty: int, user_id: int, fault_id: int
) -> None:
    """Return `qty` repaired units from faulty stock to usable stock (FR-36).

    Effect (D-04): faulty_qty -= qty, stock_qty += qty; one ONARIM movement that stores fault_id
    (D-31); audit STOCK_MOVEMENT_CREATED; low-stock check (may resolve DUSUK_STOK). Locks the
    equipment row and never commits.

    Args:
        session: the caller's database session (the fault transition's transaction).
        equipment_id: the repaired equipment.
        qty: repaired units (> 0).
        user_id: the user who completes the repair (movement author).
        fault_id: the fault report that is resolved (ÇÖZÜLDÜ), stored on the movement.

    Raises:
        NotFoundError (404): no equipment with this id.
        BusinessRuleError (409) rule "BR-01": qty > faulty_qty (quantities never go negative).

    Called by: facilities/faults (Hilana), flow F3 step 3a.
    """
    equipment = _locked_equipment(session, equipment_id, qty)
    was_low = _is_low(equipment)  # state before the change, read under the row lock
    if qty > equipment.faulty_qty:
        raise BusinessRuleError(
            "BR-01", MORE_THAN_FAULTY, {"faulty": equipment.faulty_qty, "requested": qty}
        )
    _record_movement(session, equipment, MovementType.ONARIM, qty, user_id, fault_id=fault_id)
    equipment.faulty_qty -= qty
    equipment.stock_qty += qty
    _finish_change(session, equipment, was_low)


def scrap(session: Session, equipment_id: int, qty: int, user_id: int, fault_id: int) -> None:
    """Remove `qty` faulty units permanently after the scrap approval (FR-36, BR-14).

    Effect (D-04): faulty_qty -= qty; one HURDA movement that stores fault_id; a SERINO unit also
    gets status HURDA (it can never be assigned again) with an EQUIPMENT_STATUS_CHANGED audit
    row. Audit STOCK_MOVEMENT_CREATED; low-stock check. Locks the equipment row and never commits.

    Args:
        session: the caller's database session (the scrap approval's transaction).
        equipment_id: the scrapped equipment.
        qty: scrapped units (> 0).
        user_id: the Yönetici who approved the scrap (movement author).
        fault_id: the fault report that becomes HURDA, stored on the movement.

    Raises:
        NotFoundError (404): no equipment with this id.
        BusinessRuleError (409) rule "BR-01": qty > faulty_qty (quantities never go negative).

    Called by: facilities/faults (Hilana), flow F3 step 3b. Scrap approval is postponed in the
    MVP; the signature is published so the contract is complete.
    """
    equipment = _locked_equipment(session, equipment_id, qty)
    was_low = _is_low(equipment)  # state before the change, read under the row lock
    if qty > equipment.faulty_qty:
        raise BusinessRuleError(
            "BR-01", MORE_THAN_FAULTY, {"faulty": equipment.faulty_qty, "requested": qty}
        )
    _record_movement(session, equipment, MovementType.HURDA, qty, user_id, fault_id=fault_id)
    equipment.faulty_qty -= qty
    if equipment.track_type == TrackType.SERINO:
        # BR-14: a scrapped serial unit can never be assigned or reactivated.
        old_status = equipment.status
        equipment.status = EquipmentStatus.HURDA
        audit.log(
            session,
            user_id,
            AuditAction.EQUIPMENT_STATUS_CHANGED,
            EQUIPMENT_ENTITY,
            equipment.equipment_id,
            {"old": old_status, "new": EquipmentStatus.HURDA, "fault_id": fault_id},
        )
    _finish_change(session, equipment, was_low)
