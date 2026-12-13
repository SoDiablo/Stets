"""[F6] #22 - repair completion returns the item to stock (M2-HIL-06, repair part).

FR-35 / FR-36 (SRS §8.4 step 3a, integration-map F3): Onarımda → Çözüldü sets the resolved time
and calls inventory.restore_from_repair for an equipment fault (faulty −n, stock +n); after the
repair the quantity can be assigned again; a resolved fault cannot change any more.

Lina's restore_from_repair / assert_assignable / issue_for_assignment are replaced by the stand-in
in inventory_stub.py (published L1 signatures, D-04 effects) until [L7] #15 is merged.
"""

from sqlalchemy.orm import Session

from app.modules.facilities.faults.models import FaultReport, FaultStatus
from tests.clients import ApiClient
from tests.facilities.inventory_stub import InventoryStub
from tests.factories import make_equipment, make_facility, make_fault_report, make_person

URL = "/api/v1/faults"


def move(api: ApiClient, fault_id: int, *steps: str, note: str | None = None):
    response = None
    for step in steps:
        body = {"to_status": step} if note is None else {"to_status": step, "note": note}
        response = api.post(f"{URL}/{fault_id}/transitions", json=body)
        assert response.status_code == 200, response.text
    return response


def report_equipment_fault(api: ApiClient, equipment_id: int, qty: int) -> dict:
    response = api.post(
        URL,
        json={
            "equipment_id": equipment_id,
            "description": "Ağ yırtık",
            "severity": "YUKSEK",
            "affected_qty": qty,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_repair_returns_the_units_to_usable_stock(
    teknik_client: ApiClient, db_session: Session, inventory: InventoryStub
):
    """AT-FR-36: stock 10, fault 2 → 8 / 2; Çözüldü → 10 / 0 with an ONARIM call for the fault."""
    nets = make_equipment(db_session, stock_qty=10)
    fault = report_equipment_fault(teknik_client, nets.equipment_id, 2)
    db_session.refresh(nets)
    assert (nets.stock_qty, nets.faulty_qty) == (8, 2)

    resolved = move(
        teknik_client, fault["fault_id"], "INCELEMEDE", "ONARIMDA", "COZULDU", note="Ağ dikildi"
    ).json()

    assert resolved["status"] == "COZULDU"
    assert resolved["resolved_at"] is not None
    assert resolved["resolution_note"] == "Ağ dikildi"
    assert inventory.named("restore_from_repair") == [
        (nets.equipment_id, 2, teknik_client.user.user_id, fault["fault_id"])
    ]
    db_session.refresh(nets)
    assert (nets.stock_qty, nets.faulty_qty) == (10, 0)


def test_only_the_cozuldu_step_restores_stock(
    teknik_client: ApiClient, db_session: Session, inventory: InventoryStub
):
    unit = make_equipment(db_session, stock_qty=5)
    fault = report_equipment_fault(teknik_client, unit.equipment_id, 1)

    move(teknik_client, fault["fault_id"], "INCELEMEDE", "ONARIMDA")

    assert inventory.named("restore_from_repair") == []
    db_session.refresh(unit)
    assert (unit.stock_qty, unit.faulty_qty) == (4, 1)


def test_a_resolved_fault_cannot_change_and_restores_only_once(
    teknik_client: ApiClient, db_session: Session, inventory: InventoryStub
):
    unit = make_equipment(db_session, stock_qty=4)
    fault = report_equipment_fault(teknik_client, unit.equipment_id, 2)
    move(teknik_client, fault["fault_id"], "INCELEMEDE", "ONARIMDA", "COZULDU")

    for step in ("ONARIMDA", "INCELEMEDE", "COZULDU"):
        again = teknik_client.post(
            f"{URL}/{fault['fault_id']}/transitions", json={"to_status": step}
        )
        assert again.status_code == 409, again.text
        assert again.json()["error"]["rule"] == "FR-34"

    assert len(inventory.named("restore_from_repair")) == 1
    db_session.refresh(unit)
    assert (unit.stock_qty, unit.faulty_qty) == (4, 0)


def test_after_the_repair_the_quantity_can_be_assigned_again(
    teknik_client: ApiClient,
    depo_client: ApiClient,
    db_session: Session,
    inventory: InventoryStub,
):
    """BR-10 + FR-36 through Hussam's real assignment endpoint: faulty units are not assignable;
    once repaired they are."""
    balls = make_equipment(db_session, stock_qty=5)
    person = make_person(db_session)
    fault = report_equipment_fault(teknik_client, balls.equipment_id, 3)  # stock 2, faulty 3

    def assign(qty: int):
        return depo_client.post(
            "/api/v1/assignments",
            json={
                "person_id": person.person_id,
                "equipment_id": balls.equipment_id,
                "quantity": qty,
            },
        )

    blocked = assign(4)
    move(teknik_client, fault["fault_id"], "INCELEMEDE", "ONARIMDA", "COZULDU")
    allowed = assign(4)

    assert blocked.status_code == 409 and blocked.json()["error"]["rule"] == "BR-04"
    assert allowed.status_code == 201, allowed.text
    db_session.refresh(balls)
    assert (balls.stock_qty, balls.faulty_qty) == (1, 0)


def test_a_damaged_return_can_be_repaired_back_into_stock(
    teknik_client: ApiClient, db_session: Session, inventory: InventoryStub
):
    """Process S2 (MVP_PLAN §2): damaged return → fault → repair → usable stock again."""
    from app.modules.facilities.faults.service import create_fault_from_return
    from tests.factories import make_assignment

    bags = make_equipment(db_session, stock_qty=5)
    assignment = make_assignment(db_session, bags)
    fault_id = create_fault_from_return(
        db_session,
        bags.equipment_id,
        1,
        assignment.assignment_id,
        teknik_client.user.user_id,
        "Askı koptu",
        "DUSUK",
    )
    db_session.flush()
    db_session.refresh(bags)
    assert (bags.stock_qty, bags.faulty_qty) == (5, 1)  # IADE: stock unchanged

    move(teknik_client, fault_id, "INCELEMEDE", "ONARIMDA", "COZULDU")

    db_session.refresh(bags)
    assert (bags.stock_qty, bags.faulty_qty) == (6, 0)
    assert db_session.get(FaultReport, fault_id).status == FaultStatus.COZULDU


def test_a_facility_fault_needs_no_stock_change(
    teknik_client: ApiClient, db_session: Session, inventory: InventoryStub
):
    fault = make_fault_report(
        db_session, facility_id=make_facility(db_session).facility_id, status=FaultStatus.ONARIMDA
    )

    move(teknik_client, fault.fault_id, "COZULDU")

    assert inventory.named("restore_from_repair") == []
    db_session.refresh(fault)
    assert fault.status == FaultStatus.COZULDU and fault.resolved_at is not None


def test_a_failed_stock_return_keeps_the_fault_open(
    teknik_client: ApiClient, db_session: Session, inventory: InventoryStub
):
    """If Lina's service refuses (e.g. faulty stock already gone), nothing is marked solved."""
    unit = make_equipment(db_session, stock_qty=3, faulty_qty=0)
    fault = make_fault_report(db_session, unit, status=FaultStatus.ONARIMDA, affected_qty=2)

    response = teknik_client.post(
        f"{URL}/{fault.fault_id}/transitions", json={"to_status": "COZULDU"}
    )

    assert response.status_code == 409, response.text
    assert response.json()["error"]["rule"] == "BR-01"
    db_session.refresh(unit)
    assert (unit.stock_qty, unit.faulty_qty) == (3, 0)
    db_session.refresh(fault)
    assert (fault.status, fault.resolved_at) == (FaultStatus.ONARIMDA, None)
