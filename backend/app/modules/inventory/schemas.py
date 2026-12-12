"""Inventory (categories, equipment, stock movements) - request and response schemas (Pydantic).

Owner: Lina (Linassar). Filled by: M2-LIN-02 (categories), M2-LIN-03 (equipment), M2-LIN-04
(stock movements), M2-LIN-06 (list, search, filters).

Field names and shapes follow api-contracts §4; Turkish messages (NFR-09).
"""

import enum
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.core.time import UtcDateTime
from app.modules.inventory.models import (
    EquipmentStatus,
    MovementDirection,
    MovementType,
    TrackType,
)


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


# --- Equipment (FR-06, BR-02, BR-05, D-12) -------------------------------------------------------

EquipmentName = Annotated[str, Field(min_length=1, max_length=120), AfterValidator(_required_text)]
Unit = Annotated[str, Field(min_length=1, max_length=20), AfterValidator(_required_text)]
SerialNo = Annotated[str | None, Field(max_length=80), AfterValidator(_optional_text)]
CategoryId = Annotated[int, Field(gt=0)]
# BR-02: the minimum stock is a whole number, 0 or more (-1, 2.5 and "abc" are rejected).
MinStock = Annotated[int, Field(ge=0)]
InitialQty = Annotated[int | None, Field(ge=0)]


class StockState(enum.StrEnum):
    """Derived from stock_qty and min_stock (D-17): Tükendi = 0, Düşük Stok = 0 < stock <= min,
    Yeterli = stock > min."""

    YETERLI = "YETERLI"
    DUSUK = "DUSUK"
    TUKENDI = "TUKENDI"


class EquipmentCreate(BaseModel):
    """`POST /equipment` (FR-06). `initial_qty > 0` is recorded as a GIRIS movement in the same
    transaction. Serial rules (D-12) are checked in the service so each error names its field."""

    model_config = ConfigDict(extra="forbid")

    name: EquipmentName
    category_id: CategoryId
    track_type: TrackType
    serial_no: SerialNo = None
    unit: Unit
    min_stock: MinStock
    initial_qty: InitialQty = None


class EquipmentUpdate(BaseModel):
    """`PATCH /equipment/{id}` - partial. Stock is never edited here (FR-06): `stock_qty` and
    every other field outside the contract are rejected with 400. No field can be cleared."""

    model_config = ConfigDict(extra="forbid")

    name: EquipmentName | None = None
    category_id: CategoryId | None = None
    unit: Unit | None = None
    min_stock: MinStock | None = None


class EquipmentStatusChange(BaseModel):
    """`PATCH /equipment/{id}/status` - passivate or activate (FR-06). HURDA is set only by the
    scrap flow, never through this endpoint."""

    model_config = ConfigDict(extra="forbid")

    status: Literal[EquipmentStatus.AKTIF, EquipmentStatus.PASIF]


class CategoryRef(BaseModel):
    category_id: int
    category_name: str


class EquipmentOut(BaseModel):
    """Equipment object of api-contracts §4. Never contains assigned quantities (integration-map
    §1): stock_qty is the usable stock in the warehouse, faulty_qty the units held as faulty."""

    equipment_id: int
    name: str
    category: CategoryRef
    track_type: TrackType
    serial_no: str | None
    unit: str
    stock_qty: int
    min_stock: int
    faulty_qty: int
    stock_state: StockState
    status: EquipmentStatus
    has_open_low_stock_alert: bool


# --- Stock movements (FR-08, FR-09, FR-10, BR-01, D-04) ------------------------------------------

Note = Annotated[str | None, Field(max_length=500), AfterValidator(_optional_text)]
# Only these three are created by hand; ZIMMET, IADE, ARIZA, ONARIM and HURDA come from the
# service functions other modules call (api-contracts §4).
ManualMovementType = Literal[MovementType.GIRIS, MovementType.CIKIS, MovementType.DUZELTME]


class StockMovementCreate(BaseModel):
    """`POST /stock-movements`. `direction` belongs to DUZELTME only (D-04), and a DUZELTME needs
    a note (P-07); both are checked in the service so each error names its field."""

    model_config = ConfigDict(extra="forbid")

    equipment_id: Annotated[int, Field(gt=0)]
    movement_type: ManualMovementType
    quantity: Annotated[int, Field(gt=0)]
    direction: MovementDirection | None = None
    note: Note = None


class StockMovementOut(BaseModel):
    """One movement row (FR-08: date, quantity, user, note) with the names the lists show."""

    movement_id: int
    equipment_id: int
    equipment_name: str
    unit: str
    movement_type: MovementType
    direction: MovementDirection | None
    quantity: int
    movement_date: UtcDateTime
    user_id: int
    user_name: str
    note: str | None
    assignment_id: int | None
    fault_id: int | None


class StockMovementResult(BaseModel):
    """`201 {movement, equipment}`: the new row and the product with its updated stock."""

    movement: StockMovementOut
    equipment: EquipmentOut
