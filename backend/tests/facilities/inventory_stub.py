"""Stand-in for Lina's inventory service in Hilana's tests (MVP_PLAN §3).

[L1] #9 published the signatures (integration-map §2, PR #54); [L3] #11 / [L7] #15 implement them.
Until they are on main, tests replace the functions with these stand-ins: same names, same
parameters, and the quantity effects of the published docstrings (D-04), so the fault tests can
check stock numbers. Every call is recorded. When Lina's functions are merged the tests can drop
the stub — the expected numbers stay the same.
"""

from dataclasses import dataclass, field
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app.core.errors import BusinessRuleError, NotFoundError
from app.modules.inventory.models import Equipment


@dataclass
class InventoryStub:
    calls: list[tuple[str, tuple[Any, ...]]] = field(default_factory=list)

    def _equipment(self, session: Session, equipment_id: int) -> Equipment:
        equipment = session.get(Equipment, equipment_id, with_for_update=True)
        if equipment is None:
            raise NotFoundError("Ürün bulunamadı.")
        return equipment

    # get_equipment(session, equipment_id) -> Equipment
    def get_equipment(self, session: Session, equipment_id: int) -> Equipment:
        self.calls.append(("get_equipment", (equipment_id,)))
        return self._equipment(session, equipment_id)

    # mark_faulty(session, equipment_id, qty, user_id, fault_id, source) -> None
    def mark_faulty(
        self,
        session: Session,
        equipment_id: int,
        qty: int,
        user_id: int,
        fault_id: int,
        source: str,
    ) -> None:
        self.calls.append(("mark_faulty", (equipment_id, qty, user_id, fault_id, source)))
        equipment = self._equipment(session, equipment_id)
        if source == "DEPO":
            if qty > equipment.stock_qty:
                raise BusinessRuleError(
                    "BR-01", "Stok miktarı negatif olamaz.", {"available": equipment.stock_qty}
                )
            equipment.stock_qty -= qty
        equipment.faulty_qty += qty
        session.flush()

    # restore_from_repair(session, equipment_id, qty, user_id, fault_id) -> None
    def restore_from_repair(
        self, session: Session, equipment_id: int, qty: int, user_id: int, fault_id: int
    ) -> None:
        self.calls.append(("restore_from_repair", (equipment_id, qty, user_id, fault_id)))
        equipment = self._equipment(session, equipment_id)
        if qty > equipment.faulty_qty:
            raise BusinessRuleError("BR-01", "Arızalı stok miktarı negatif olamaz.")
        equipment.faulty_qty -= qty
        equipment.stock_qty += qty
        session.flush()

    # assert_assignable(session, equipment_id, qty) -> None  (BR-04; faulty units never count)
    def assert_assignable(self, session: Session, equipment_id: int, qty: int) -> None:
        self.calls.append(("assert_assignable", (equipment_id, qty)))
        equipment = self._equipment(session, equipment_id)
        if qty > equipment.stock_qty:
            raise BusinessRuleError(
                "BR-04",
                "Zimmet miktarı kullanılabilir stoktan fazla olamaz.",
                {"available": equipment.stock_qty, "requested": qty},
            )

    # issue_for_assignment(session, equipment_id, qty, user_id, assignment_id) -> None
    def issue_for_assignment(
        self, session: Session, equipment_id: int, qty: int, user_id: int, assignment_id: int
    ) -> None:
        self.calls.append(("issue_for_assignment", (equipment_id, qty, user_id, assignment_id)))
        equipment = self._equipment(session, equipment_id)
        equipment.stock_qty -= qty
        session.flush()

    def named(self, name: str) -> list[tuple[Any, ...]]:
        return [args for called, args in self.calls if called == name]


@pytest.fixture
def inventory(monkeypatch: pytest.MonkeyPatch) -> InventoryStub:
    from app.modules.inventory import service as inventory_service

    stub = InventoryStub()
    for name in (
        "get_equipment",
        "mark_faulty",
        "restore_from_repair",
        "assert_assignable",
        "issue_for_assignment",
    ):
        monkeypatch.setattr(inventory_service, name, getattr(stub, name), raising=False)
    return stub
