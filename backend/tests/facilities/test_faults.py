"""[F5] #21 - fault reports, severity and status (M2-HIL-05) and create_fault_from_return (H7).

Acceptance tests AT-FR-33, AT-FR-34, AT-FR-35 and the fault part of AT-BR-10 / AT-BR-14
(traceability matrix). Lina's inventory functions are replaced by the stand-in in
inventory_stub.py (exact published signatures, D-04 quantity effects) until [L7] #15 is merged.
"""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import AuditLog, RoleName
from app.modules.facilities.faults import service
from app.modules.facilities.faults.models import FaultReport, FaultSeverity, FaultStatus
from app.modules.inventory.models import EquipmentStatus, MovementType, StockMovement
from tests.clients import ApiClient
from tests.facilities.inventory_stub import InventoryStub
from tests.factories import (
    STAFF_ROLES,
    make_assignment,
    make_equipment,
    make_facility,
    make_fault_report,
    make_member,
    make_person,
    make_user,
)

URL = "/api/v1/faults"


def report(api: ApiClient, **body) -> dict:
    response = api.post(
        URL, json={"description": "Kale direği kırık", "severity": "YUKSEK", **body}
    )
    assert response.status_code == 201, response.text
    return response.json()


def move(api: ApiClient, fault_id: int, to_status: str, note: str | None = None):
    body = {"to_status": to_status} if note is None else {"to_status": to_status, "note": note}
    return api.post(f"{URL}/{fault_id}/transitions", json=body)


def field_errors(response) -> dict[str, str]:
    assert response.status_code == 400, response.text
    return response.json()["error"]["details"]["fields"]


def rule(response) -> str:
    assert response.status_code == 409, response.text
    return response.json()["error"]["rule"]


def audit_actions(session: Session, fault_id: int) -> list[str]:
    return list(
        session.scalars(
            select(AuditLog.action)
            .where(AuditLog.entity_type == "fault_report", AuditLog.entity_id == fault_id)
            .order_by(AuditLog.audit_id)
        )
    )


# --- FR-33: report (every role, exactly one target) -----------------------------------------------


@pytest.mark.parametrize("role", STAFF_ROLES)
def test_at_fr_33_every_staff_role_reports_a_facility_fault(
    role: RoleName, client_as, db_session: Session
):
    api = client_as(role)
    field = make_facility(db_session, name=f"Saha {role.value}")

    fault = report(api, facility_id=field.facility_id)

    assert fault["status"] == "ACIK"
    assert fault["target"] == "SAHA"
    assert fault["facility_name"] == field.name
    assert fault["reported_by"] == api.user.user_id
    assert fault["fault_id"] > 0  # the fault number in the response
    assert audit_actions(db_session, fault["fault_id"]) == ["FAULT_REPORTED"]


def test_at_fr_33_both_targets_or_none_is_400(
    teknik_client: ApiClient, db_session: Session, inventory: InventoryStub
):
    field = make_facility(db_session)
    unit = make_equipment(db_session)
    base = {"description": "Arıza", "severity": "ORTA"}

    both = teknik_client.post(
        URL,
        json={
            **base,
            "facility_id": field.facility_id,
            "equipment_id": unit.equipment_id,
            "affected_qty": 1,
        },
    )
    none = teknik_client.post(URL, json=base)

    assert "ekipmana veya bir sahaya" in field_errors(both)["equipment_id"]
    assert "facility_id" in field_errors(none)


def test_at_fr_33_equipment_fault_without_quantity_is_400(
    depo_client: ApiClient, db_session: Session, inventory: InventoryStub
):
    unit = make_equipment(db_session)

    response = depo_client.post(
        URL, json={"equipment_id": unit.equipment_id, "description": "Yırtık", "severity": "ORTA"}
    )

    assert (
        field_errors(response)["affected_qty"] == "Ekipman arızasında etkilenen miktar zorunludur."
    )
    assert inventory.named("mark_faulty") == []


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"affected_qty": 0}, "affected_qty"),
        ({"severity": "ACIL"}, "severity"),
        ({"description": "   "}, "description"),
    ],
)
def test_invalid_fields_are_400(
    body: dict, field: str, teknik_client: ApiClient, db_session: Session, inventory
):
    unit = make_equipment(db_session)
    payload = {
        "equipment_id": unit.equipment_id,
        "description": "Yırtık",
        "severity": "ORTA",
        "affected_qty": 1,
        **body,
    }

    assert field in field_errors(teknik_client.post(URL, json=payload))


def test_a_facility_fault_has_no_quantity(teknik_client: ApiClient, db_session: Session):
    field = make_facility(db_session)

    response = teknik_client.post(
        URL,
        json={
            "facility_id": field.facility_id,
            "description": "Çim yıpranmış",
            "severity": "DUSUK",
            "affected_qty": 2,
        },
    )

    assert "affected_qty" in field_errors(response)


def test_unknown_target_is_404(teknik_client: ApiClient, inventory: InventoryStub):
    no_field = teknik_client.post(
        URL, json={"facility_id": 999_999, "description": "x", "severity": "ORTA"}
    )
    no_unit = teknik_client.post(
        URL,
        json={"equipment_id": 999_999, "description": "x", "severity": "ORTA", "affected_qty": 1},
    )

    assert no_field.status_code == 404
    assert no_unit.status_code == 404


# --- FR-35, BR-10: warehouse equipment fault → faulty stock ---------------------------------------


def test_at_fr_35_stock_10_fault_3_gives_stock_7_faulty_3(
    depo_client: ApiClient, db_session: Session, inventory: InventoryStub
):
    unit = make_equipment(db_session, stock_qty=10, name="Futbol Topu")

    fault = report(depo_client, equipment_id=unit.equipment_id, affected_qty=3, severity="ORTA")

    assert inventory.named("mark_faulty") == [
        (unit.equipment_id, 3, depo_client.user.user_id, fault["fault_id"], "DEPO")
    ]
    db_session.refresh(unit)
    assert (unit.stock_qty, unit.faulty_qty) == (7, 3)
    assert (fault["target"], fault["equipment_name"], fault["affected_qty"]) == (
        "EKIPMAN",
        "Futbol Topu",
        3,
    )


def test_p_07_more_than_the_usable_stock_is_refused(
    teknik_client: ApiClient, db_session: Session, inventory: InventoryStub
):
    unit = make_equipment(db_session, stock_qty=2)

    response = teknik_client.post(
        URL,
        json={
            "equipment_id": unit.equipment_id,
            "description": "Patlak",
            "severity": "ORTA",
            "affected_qty": 3,
        },
    )

    assert rule(response) == "BR-01"
    db_session.refresh(unit)
    assert (unit.stock_qty, unit.faulty_qty) == (2, 0)


# --- FR-34, BR-14: status flow --------------------------------------------------------------------


def test_at_fr_34_allowed_transitions_in_order(teknik_client: ApiClient, db_session: Session):
    field = make_facility(db_session)
    fault = report(teknik_client, facility_id=field.facility_id)

    steps = [
        move(teknik_client, fault["fault_id"], "INCELEMEDE"),
        move(teknik_client, fault["fault_id"], "ONARIMDA"),
        move(teknik_client, fault["fault_id"], "COZULDU", note="Direk değiştirildi"),
    ]

    assert [step.status_code for step in steps] == [200, 200, 200]
    resolved = steps[-1].json()
    assert resolved["status"] == "COZULDU"
    assert resolved["resolved_at"] is not None and resolved["resolved_at"].endswith("Z")
    assert resolved["resolution_note"] == "Direk değiştirildi"
    assert audit_actions(db_session, fault["fault_id"]) == [
        "FAULT_REPORTED",
        "FAULT_STATUS_CHANGED",
        "FAULT_STATUS_CHANGED",
        "FAULT_STATUS_CHANGED",
    ]


@pytest.mark.parametrize(
    ("start", "wanted"),
    [
        (FaultStatus.ACIK, "COZULDU"),  # AT-FR-34: skipped steps
        (FaultStatus.ACIK, "ONARIMDA"),
        (FaultStatus.INCELEMEDE, "COZULDU"),
        (FaultStatus.ONARIMDA, "INCELEMEDE"),  # backwards
        (FaultStatus.INCELEMEDE, "INCELEMEDE"),  # same status
    ],
)
def test_at_fr_34_any_other_transition_is_409(
    start: FaultStatus, wanted: str, teknik_client: ApiClient, db_session: Session
):
    fault = make_fault_report(
        db_session, facility_id=make_facility(db_session).facility_id, status=start
    )

    response = move(teknik_client, fault.fault_id, wanted)

    assert rule(response) == "FR-34"
    db_session.refresh(fault)
    assert fault.status == start


def test_cozuldu_is_final(teknik_client: ApiClient, db_session: Session):
    fault = make_fault_report(
        db_session, facility_id=make_facility(db_session).facility_id, status=FaultStatus.COZULDU
    )

    response = move(teknik_client, fault.fault_id, "ONARIMDA")

    assert rule(response) == "FR-34"
    assert "kapanmıştır" in response.json()["error"]["message"]


def test_at_br_14_hurda_is_final(teknik_client: ApiClient, db_session: Session):
    fault = make_fault_report(db_session, status=FaultStatus.HURDA)

    assert rule(move(teknik_client, fault.fault_id, "ONARIMDA")) == "BR-14"


def test_hurda_is_not_a_transition_target(teknik_client: ApiClient, db_session: Session):
    """HURDA comes only with the scrap approval (Yönetici, D-08 — postponed in the MVP)."""
    fault = make_fault_report(db_session, status=FaultStatus.ONARIMDA)

    assert "to_status" in field_errors(move(teknik_client, fault.fault_id, "HURDA"))


@pytest.mark.parametrize("role_fixture", ["depo_client", "yonetici_client"])
def test_at_fr_34_only_teknik_personel_moves_a_fault(
    role_fixture: str, request: pytest.FixtureRequest, db_session: Session
):
    api: ApiClient = request.getfixturevalue(role_fixture)
    fault = make_fault_report(db_session, facility_id=make_facility(db_session).facility_id)

    assert move(api, fault.fault_id, "INCELEMEDE").status_code == 403


def test_unknown_fault_is_404(teknik_client: ApiClient):
    assert move(teknik_client, 999_999, "INCELEMEDE").status_code == 404
    assert teknik_client.get(f"{URL}/999999").status_code == 404


def test_faults_are_never_deleted(teknik_client: ApiClient, db_session: Session):
    fault = make_fault_report(db_session, facility_id=make_facility(db_session).facility_id)

    assert teknik_client.delete(f"{URL}/{fault.fault_id}").status_code == 405


def test_unusable_equipment_lists_open_fault_with_quantity_and_serial(
    depo_client: ApiClient, db_session: Session
):
    equipment = make_equipment(db_session, serial=True, stock_qty=0, faulty_qty=1)
    fault = make_fault_report(
        db_session,
        equipment=equipment,
        status=FaultStatus.ONARIMDA,
        affected_qty=1,
        description="Seri numaralı parça kırık",
    )

    response = depo_client.get("/api/v1/faults/unusable-equipment")

    assert response.status_code == 200, response.text
    item = next(
        row for row in response.json()["items"] if row["equipment_id"] == equipment.equipment_id
    )
    assert item["serial_no"] == equipment.serial_no
    assert item["faulty_qty"] == 1
    assert item["open_fault_count"] == 1
    assert fault.fault_id in item["fault_ids"]
    assert item["reason"] == "arizali"


def test_unusable_equipment_includes_hurda_and_passive_but_not_resolved(
    depo_client: ApiClient, db_session: Session
):
    hurda = make_equipment(db_session, status=EquipmentStatus.HURDA, stock_qty=0)
    passive = make_equipment(db_session, status=EquipmentStatus.PASIF)
    resolved_equipment = make_equipment(db_session, faulty_qty=0)
    make_fault_report(
        db_session, equipment=resolved_equipment, status=FaultStatus.COZULDU, affected_qty=1
    )

    response = depo_client.get("/api/v1/faults/unusable-equipment")
    assert response.status_code == 200, response.text
    ids = {row["equipment_id"] for row in response.json()["items"]}
    assert {hurda.equipment_id, passive.equipment_id}.issubset(ids)
    assert resolved_equipment.equipment_id not in ids


def test_unusable_equipment_filters_reason_category_and_search(
    depo_client: ApiClient, db_session: Session
):
    hurda = make_equipment(
        db_session, name="Filtre Hurda Topu", status=EquipmentStatus.HURDA, stock_qty=0
    )
    passive = make_equipment(db_session, name="Filtre Pasif Topu", status=EquipmentStatus.PASIF)

    by_reason = depo_client.get(
        "/api/v1/faults/unusable-equipment", params={"reason": "hurdaya_ayrilmis"}
    )
    assert [row["equipment_id"] for row in by_reason.json()["items"]] == [hurda.equipment_id]

    by_category = depo_client.get(
        "/api/v1/faults/unusable-equipment",
        params={"category_id": passive.category_id},
    )
    assert [row["equipment_id"] for row in by_category.json()["items"]] == [passive.equipment_id]

    by_search = depo_client.get("/api/v1/faults/unusable-equipment", params={"q": "Filtre Pasif"})
    assert [row["equipment_id"] for row in by_search.json()["items"]] == [passive.equipment_id]


@pytest.mark.parametrize("role_fixture", ["yonetici_client", "depo_client", "teknik_client"])
def test_unusable_equipment_is_readable_by_all_roles(
    role_fixture: str, request: pytest.FixtureRequest
):
    api: ApiClient = request.getfixturevalue(role_fixture)
    assert api.get("/api/v1/faults/unusable-equipment").status_code == 200


def test_unusable_equipment_requires_auth(client: ApiClient):
    assert client.get("/api/v1/faults/unusable-equipment").status_code == 401


# --- List and detail ------------------------------------------------------------------------------


def ids(response) -> list[int]:
    assert response.status_code == 200, response.text
    return [item["fault_id"] for item in response.json()["items"]]


def test_list_filters_by_status_severity_and_target(
    depo_client: ApiClient, db_session: Session, inventory: InventoryStub
):
    field = make_facility(db_session)
    unit = make_equipment(db_session)
    reporter = make_user(db_session, RoleName.TEKNIK_PERSONEL)
    open_field = make_fault_report(
        db_session,
        reported_by=reporter,
        facility_id=field.facility_id,
        severity=FaultSeverity.YUKSEK,
    )
    repairing_unit = make_fault_report(
        db_session, unit, reporter, status=FaultStatus.ONARIMDA, severity=FaultSeverity.DUSUK
    )

    by_field = depo_client.get(URL, params={"facility_id": field.facility_id})
    by_unit = depo_client.get(URL, params={"equipment_id": unit.equipment_id})
    repairing = depo_client.get(
        URL, params={"status": "ONARIMDA", "equipment_id": unit.equipment_id}
    )
    high = depo_client.get(URL, params={"severity": "YUKSEK", "facility_id": field.facility_id})
    equipment_only = depo_client.get(URL, params={"target": "EKIPMAN"})
    fields_only = depo_client.get(URL, params={"target": "SAHA"})

    assert ids(by_field) == [open_field.fault_id]
    assert ids(by_unit) == [repairing_unit.fault_id]
    assert ids(repairing) == [repairing_unit.fault_id]
    assert ids(high) == [open_field.fault_id]
    assert repairing_unit.fault_id in ids(equipment_only)
    assert open_field.fault_id not in ids(equipment_only)
    assert open_field.fault_id in ids(fields_only)
    assert by_unit.json()["items"][0]["equipment_name"] == unit.name


def test_detail_shows_the_reporter(yonetici_client: ApiClient, db_session: Session):
    reporter = make_user(db_session, RoleName.DEPO_SORUMLUSU, full_name="Ali Veli")
    fault = make_fault_report(
        db_session, reported_by=reporter, facility_id=make_facility(db_session).facility_id
    )

    body = yonetici_client.get(f"{URL}/{fault.fault_id}").json()

    assert (body["fault_id"], body["reported_by_name"]) == (fault.fault_id, "Ali Veli")


def test_an_open_facility_fault_blocks_reopening_until_resolved(
    teknik_client: ApiClient, db_session: Session
):
    """BR-12 / D-13 with F1: ARIZALI → ACIK only after the fault is Çözüldü."""
    field = make_facility(db_session)
    status_url = f"/api/v1/facilities/{field.facility_id}/status"
    teknik_client.post(status_url, json={"status": "ARIZALI", "reason": "Kale direği kırık"})
    fault = report(teknik_client, facility_id=field.facility_id)

    blocked = teknik_client.post(status_url, json={"status": "ACIK", "reason": "Onarıldı"})
    for step in ("INCELEMEDE", "ONARIMDA", "COZULDU"):
        move(teknik_client, fault["fault_id"], step)
    reopened = teknik_client.post(status_url, json={"status": "ACIK", "reason": "Onarıldı"})

    assert rule(blocked) == "BR-12"
    assert reopened.status_code == 200, reopened.text


# --- create_fault_from_return (H7) for Hussam's damaged returns -----------------------------------


def test_h7_damaged_return_creates_an_open_fault_and_faulty_stock(
    db_session: Session, inventory: InventoryStub
):
    """BR-08, D-04: faulty +qty, usable stock unchanged (the units were out on assignment)."""
    unit = make_equipment(db_session, stock_qty=6)
    receiver = make_user(db_session, RoleName.DEPO_SORUMLUSU)
    assignment = make_assignment(db_session, unit)

    fault_id = service.create_fault_from_return(
        db_session,
        unit.equipment_id,
        2,
        assignment.assignment_id,
        receiver.user_id,
        "Askı koptu",
        "DUSUK",
    )

    fault = db_session.get(FaultReport, fault_id)
    assert (fault.status, fault.affected_qty, fault.severity) == (
        FaultStatus.ACIK,
        2,
        FaultSeverity.DUSUK,
    )
    assert (fault.equipment_id, fault.facility_id, fault.reported_by) == (
        unit.equipment_id,
        None,
        receiver.user_id,
    )
    assert inventory.named("mark_faulty") == [
        (unit.equipment_id, 2, receiver.user_id, fault_id, "IADE")
    ]
    db_session.refresh(unit)
    assert (unit.stock_qty, unit.faulty_qty) == (6, 2)
    entry = db_session.scalar(
        select(AuditLog).where(AuditLog.entity_id == fault_id, AuditLog.action == "FAULT_REPORTED")
    )
    assert entry.details["source"] == "IADE"
    assert entry.details["assignment_id"] == assignment.assignment_id


def test_h7_accepts_the_enum_and_falls_back_to_a_description(
    db_session: Session, inventory: InventoryStub
):
    unit = make_equipment(db_session)
    receiver = make_user(db_session, RoleName.DEPO_SORUMLUSU)
    assignment = make_assignment(db_session, unit)

    fault_id = service.create_fault_from_return(
        db_session,
        unit.equipment_id,
        1,
        assignment.assignment_id,
        receiver.user_id,
        "  ",
        FaultSeverity.ORTA,
    )

    fault = db_session.get(FaultReport, fault_id)
    assert fault.description == "İade sırasında hasar bildirildi."
    assert fault.severity == FaultSeverity.ORTA


@pytest.mark.parametrize(
    ("qty", "severity", "field"), [(0, "ORTA", "quantity"), (1, "X", "severity")]
)
def test_h7_rejects_bad_input(qty, severity, field, db_session: Session, inventory: InventoryStub):
    from app.core.errors import ValidationFailedError

    unit = make_equipment(db_session)
    with pytest.raises(ValidationFailedError) as raised:
        service.create_fault_from_return(db_session, unit.equipment_id, qty, 1, 1, "x", severity)
    assert field in raised.value.details["fields"]


def test_h7_through_hussams_return_endpoint(
    depo_client: ApiClient, db_session: Session, inventory: InventoryStub
):
    """Flow F2 with the real assignments module: a HASARLI return opens a fault (AT-FR-20)."""
    unit = make_equipment(db_session, stock_qty=8)
    assignment = make_assignment(db_session, unit, quantity=2)

    response = depo_client.post(
        f"/api/v1/assignments/{assignment.assignment_id}/returns",
        json={
            "quantity": 1,
            "return_condition": "HASARLI",
            "fault_description": "Fermuar kopmuş",
            "severity": "ORTA",
        },
    )

    assert response.status_code == 201, response.text
    fault_id = response.json()["fault_id"]
    fault = depo_client.get(f"{URL}/{fault_id}").json()
    assert (fault["status"], fault["affected_qty"], fault["description"]) == (
        "ACIK",
        1,
        "Fermuar kopmuş",
    )
    db_session.refresh(unit)
    assert (unit.stock_qty, unit.faulty_qty) == (8, 1)


def test_teknik_creates_scrap_request_and_reason_is_required(
    teknik_client: ApiClient, db_session: Session
):
    fault = make_fault_report(db_session, status=FaultStatus.ONARIMDA, affected_qty=1)
    missing = teknik_client.post(f"{URL}/{fault.fault_id}/scrap-requests", json={"quantity": 1})
    assert missing.status_code == 400
    response = teknik_client.post(
        f"{URL}/{fault.fault_id}/scrap-requests",
        json={"quantity": 1, "reason": "Onarılamıyor"},
    )
    assert response.status_code == 201, response.text
    assert response.json()["status"] == "BEKLIYOR"


# --- UI-6 / F2: the scrap request rules ---------------------------------------


def test_scrap_request_cannot_exceed_the_faulty_quantity(
    teknik_client: ApiClient, db_session: Session
):
    """UI-6 / F2: the request cannot be bigger than the faulty quantity of the fault."""
    equipment = make_equipment(db_session, stock_qty=0, faulty_qty=2)
    fault = make_fault_report(
        db_session, equipment=equipment, status=FaultStatus.ONARIMDA, affected_qty=2
    )
    too_much = teknik_client.post(
        f"{URL}/{fault.fault_id}/scrap-requests",
        json={"quantity": 3, "reason": "Onarılamıyor"},
    )
    assert too_much.status_code == 409, too_much.text
    body = too_much.json()["error"]
    assert body["message"] == "Hurda miktarı arızanın kapsadığı miktardan fazla olamaz."
    assert body["details"] == {"remaining": 2, "requested": 3}

    # The quantity the fault covers is accepted.
    allowed = teknik_client.post(
        f"{URL}/{fault.fault_id}/scrap-requests",
        json={"quantity": 2, "reason": "Onarılamıyor"},
    )
    assert allowed.status_code == 201, allowed.text


def test_only_one_pending_scrap_request_per_fault(teknik_client: ApiClient, db_session: Session):
    """UI-6 / F2: a second waiting request for the same fault is refused."""
    fault = make_fault_report(db_session, status=FaultStatus.ONARIMDA, affected_qty=2)
    first = teknik_client.post(
        f"{URL}/{fault.fault_id}/scrap-requests",
        json={"quantity": 1, "reason": "Onarılamıyor"},
    )
    assert first.status_code == 201, first.text

    second = teknik_client.post(
        f"{URL}/{fault.fault_id}/scrap-requests",
        json={"quantity": 1, "reason": "Onarılamıyor"},
    )
    assert second.status_code == 409, second.text
    assert second.json()["error"]["message"] == "Bu arıza için bekleyen bir hurda talebi var."


# --- P3-L4 (#128): the Depo Sorumlusu decides scrap requests ---------------------------------

SCRAP_URL = "/api/v1/faults/scrap-requests"


def scrap_request(api: ApiClient, fault_id: int, quantity: int = 1) -> dict:
    response = api.post(
        f"{URL}/{fault_id}/scrap-requests",
        json={"quantity": quantity, "reason": "Onarılamıyor"},
    )
    assert response.status_code == 201, response.text
    return response.json()


def scrap_movements(session: Session, equipment_id: int) -> list[StockMovement]:
    return list(
        session.scalars(
            select(StockMovement).where(
                StockMovement.equipment_id == equipment_id,
                StockMovement.movement_type == MovementType.HURDA,
            )
        )
    )


def test_a_rejected_request_frees_the_quantity_again(
    teknik_client: ApiClient, depo_client: ApiClient, db_session: Session
):
    """UI-6 / F2: a rejected request takes nothing, so the units can be requested again."""
    fault = make_fault_report(db_session, status=FaultStatus.ONARIMDA, affected_qty=1)
    request = teknik_client.post(
        f"{URL}/{fault.fault_id}/scrap-requests",
        json={"quantity": 1, "reason": "Onarılamıyor"},
    ).json()
    rejected = depo_client.post(
        f"{SCRAP_URL}/{request['request_id']}/reject",
        json={"note": "Onarım mümkün"},
    )
    assert rejected.status_code == 200, rejected.text

    again = teknik_client.post(
        f"{URL}/{fault.fault_id}/scrap-requests",
        json={"quantity": 1, "reason": "Yine de onarılamıyor"},
    )
    assert again.status_code == 201, again.text


def test_the_fault_detail_shows_the_scrap_request_history(
    teknik_client: ApiClient, depo_client: ApiClient, db_session: Session
):
    """UI-6 / F2: every role sees the scrap requests of the fault with their state and the
    names of the requester and of the user who decided."""
    fault = make_fault_report(db_session, status=FaultStatus.ONARIMDA, affected_qty=1)
    request = scrap_request(teknik_client, fault.fault_id)
    detail = teknik_client.get(f"{URL}/{fault.fault_id}").json()
    assert len(detail["scrap_requests"]) == 1
    item = detail["scrap_requests"][0]
    assert item["quantity"] == 1
    assert item["reason"] == "Onarılamıyor"
    assert item["status"] == "BEKLIYOR"
    assert item["requested_by_name"] == teknik_client.user.full_name
    assert item["decided_by_name"] is None

    depo_client.post(f"{SCRAP_URL}/{request['request_id']}/reject", json={"note": "Onarılabilir"})
    decided = teknik_client.get(f"{URL}/{fault.fault_id}").json()["scrap_requests"][0]
    assert decided["decided_by_name"] == depo_client.user.full_name


def test_teknik_request_response_names_the_requester(teknik_client: ApiClient, db_session):
    fault = make_fault_report(db_session, status=FaultStatus.ONARIMDA, affected_qty=1)

    request = scrap_request(teknik_client, fault.fault_id)

    assert request["status"] == "BEKLIYOR"
    assert request["requested_by"] == teknik_client.user.user_id
    assert request["requested_by_name"] == teknik_client.user.full_name
    assert request["decided_by_name"] is None
    assert audit_actions(db_session, fault.fault_id) == ["FAULT_SCRAP_REQUESTED"]


def test_depo_approves_scrap_and_the_faulty_stock_goes_down(
    teknik_client: ApiClient, depo_client: ApiClient, db_session: Session
):
    equipment = make_equipment(db_session, stock_qty=5, faulty_qty=3)
    fault = make_fault_report(
        db_session, equipment=equipment, status=FaultStatus.ONARIMDA, affected_qty=3
    )
    request = scrap_request(teknik_client, fault.fault_id, quantity=2)

    approved = depo_client.post(f"{SCRAP_URL}/{request['request_id']}/approve", json={})

    assert approved.status_code == 200, approved.text
    body = approved.json()
    assert body["status"] == "ONAYLANDI"
    assert body["decided_by"] == depo_client.user.user_id
    assert body["decided_by_name"] == depo_client.user.full_name
    assert body["requested_by_name"] == teknik_client.user.full_name
    db_session.refresh(fault)
    db_session.refresh(equipment)
    assert fault.status == FaultStatus.HURDA
    assert fault.scrap_approved_by == depo_client.user.user_id
    # Only the faulty quantity drops; the usable stock is not touched (D-04).
    assert (equipment.stock_qty, equipment.faulty_qty) == (5, 1)
    movements = scrap_movements(db_session, equipment.equipment_id)
    assert [(m.quantity, m.fault_id, m.user_id) for m in movements] == [
        (2, fault.fault_id, depo_client.user.user_id)
    ]
    assert audit_actions(db_session, fault.fault_id) == [
        "FAULT_SCRAP_REQUESTED",
        "FAULT_SCRAPPED",
    ]
    scrapped = db_session.scalar(
        select(AuditLog).where(
            AuditLog.action == "FAULT_SCRAPPED", AuditLog.entity_id == fault.fault_id
        )
    )
    assert scrapped.user_id == depo_client.user.user_id


def test_depo_rejects_scrap_with_a_reason_and_nothing_leaves_the_stock(
    teknik_client: ApiClient, depo_client: ApiClient, db_session: Session
):
    equipment = make_equipment(db_session, stock_qty=5, faulty_qty=2)
    fault = make_fault_report(
        db_session, equipment=equipment, status=FaultStatus.ONARIMDA, affected_qty=2
    )
    request = scrap_request(teknik_client, fault.fault_id)
    path = f"{SCRAP_URL}/{request['request_id']}/reject"

    assert depo_client.post(path, json={}).status_code == 400
    assert depo_client.post(path, json={"note": "   "}).status_code == 400
    rejected = depo_client.post(path, json={"note": "Onarım mümkün"})

    assert rejected.status_code == 200, rejected.text
    body = rejected.json()
    assert (body["status"], body["decision_note"]) == ("REDDEDILDI", "Onarım mümkün")
    assert body["decided_by_name"] == depo_client.user.full_name
    db_session.refresh(fault)
    db_session.refresh(equipment)
    assert fault.status == FaultStatus.ONARIMDA
    assert (equipment.stock_qty, equipment.faulty_qty) == (5, 2)
    assert scrap_movements(db_session, equipment.equipment_id) == []
    assert "FAULT_SCRAPPED" not in audit_actions(db_session, fault.fault_id)


@pytest.mark.parametrize("decision", ["approve", "reject"])
@pytest.mark.parametrize("role", [RoleName.YONETICI, RoleName.TEKNIK_PERSONEL, RoleName.UYE])
def test_only_the_depo_sorumlusu_can_decide(
    role, decision, client_as, teknik_client: ApiClient, db_session: Session
):
    """P3-L4: approving and rejecting is the Depo Sorumlusu's - a direct API call by any other
    role gets 403 and changes nothing."""
    equipment = make_equipment(db_session, stock_qty=0, faulty_qty=1)
    fault = make_fault_report(
        db_session, equipment=equipment, status=FaultStatus.ONARIMDA, affected_qty=1
    )
    request = scrap_request(teknik_client, fault.fault_id)
    api = client_as(user=make_member(db_session)) if role is RoleName.UYE else client_as(role)

    response = api.post(f"{SCRAP_URL}/{request['request_id']}/{decision}", json={"note": "Not"})

    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "FORBIDDEN"
    db_session.refresh(fault)
    db_session.refresh(equipment)
    assert fault.status == FaultStatus.ONARIMDA
    assert equipment.faulty_qty == 1
    listed = client_as(RoleName.DEPO_SORUMLUSU).get(SCRAP_URL, params={"status": "BEKLIYOR"})
    assert [item["request_id"] for item in listed.json()] == [request["request_id"]]


@pytest.mark.parametrize("role", [RoleName.DEPO_SORUMLUSU, RoleName.UYE])
def test_only_teknik_personel_creates_scrap_requests(role, client_as, db_session: Session):
    fault = make_fault_report(db_session, status=FaultStatus.ONARIMDA, affected_qty=1)
    api = client_as(user=make_member(db_session)) if role is RoleName.UYE else client_as(role)

    response = api.post(
        f"{URL}/{fault.fault_id}/scrap-requests", json={"quantity": 1, "reason": "Onarılamıyor"}
    )

    assert response.status_code == 403


@pytest.mark.parametrize("role", [RoleName.DEPO_SORUMLUSU, RoleName.YONETICI])
def test_depo_and_yonetici_list_the_requests_with_names(
    role, client_as, teknik_client: ApiClient, db_session: Session
):
    """The Depo Sorumlusu needs the list to decide; the Yönetici keeps read access. The names
    come with the list, so the screen never needs the Yönetici-only user list."""
    fault = make_fault_report(db_session, status=FaultStatus.ONARIMDA, affected_qty=1)
    request = scrap_request(teknik_client, fault.fault_id)

    response = client_as(role).get(SCRAP_URL, params={"status": "BEKLIYOR"})

    assert response.status_code == 200, response.text
    item = next(row for row in response.json() if row["request_id"] == request["request_id"])
    assert item["requested_by_name"] == teknik_client.user.full_name
    assert item["decided_by_name"] is None


def test_the_list_filters_by_status(
    teknik_client: ApiClient, depo_client: ApiClient, db_session: Session
):
    waiting = scrap_request(
        teknik_client,
        make_fault_report(db_session, status=FaultStatus.ONARIMDA, affected_qty=1).fault_id,
    )
    rejected = scrap_request(
        teknik_client,
        make_fault_report(db_session, status=FaultStatus.ONARIMDA, affected_qty=1).fault_id,
    )
    depo_client.post(f"{SCRAP_URL}/{rejected['request_id']}/reject", json={"note": "Hayır"})

    def ids(status: str) -> set[int]:
        rows = depo_client.get(SCRAP_URL, params={"status": status}).json()
        return {row["request_id"] for row in rows}

    assert waiting["request_id"] in ids("BEKLIYOR")
    assert rejected["request_id"] not in ids("BEKLIYOR")
    assert rejected["request_id"] in ids("REDDEDILDI")


@pytest.mark.parametrize("role", [RoleName.TEKNIK_PERSONEL, RoleName.UYE])
def test_other_roles_cannot_list_the_requests(role, client_as, db_session: Session):
    api = client_as(user=make_member(db_session)) if role is RoleName.UYE else client_as(role)

    assert api.get(SCRAP_URL).status_code == 403


def test_a_decided_request_cannot_be_decided_again(
    teknik_client: ApiClient, depo_client: ApiClient, db_session: Session
):
    equipment = make_equipment(db_session, stock_qty=0, faulty_qty=2)
    fault = make_fault_report(
        db_session, equipment=equipment, status=FaultStatus.ONARIMDA, affected_qty=2
    )
    request = scrap_request(teknik_client, fault.fault_id)
    path = f"{SCRAP_URL}/{request['request_id']}"
    assert depo_client.post(f"{path}/approve", json={}).status_code == 200

    assert rule(depo_client.post(f"{path}/approve", json={})) == "BR-14"
    assert rule(depo_client.post(f"{path}/reject", json={"note": "Geç"})) == "BR-14"
    db_session.refresh(equipment)
    assert equipment.faulty_qty == 1
    assert len(scrap_movements(db_session, equipment.equipment_id)) == 1


def test_deciding_an_unknown_request_is_404(depo_client: ApiClient):
    response = depo_client.post(f"{SCRAP_URL}/999999/approve", json={})

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Hurda talebi bulunamadı."


def test_a_failed_approval_rolls_everything_back(
    teknik_client: ApiClient, depo_client: ApiClient, db_session: Session
):
    """One transaction: when inventory.scrap refuses (not enough faulty stock, BR-01), the
    request stays waiting, the fault keeps its status and no movement or audit row is left."""
    equipment = make_equipment(db_session, stock_qty=4, faulty_qty=1)
    fault = make_fault_report(
        db_session, equipment=equipment, status=FaultStatus.ONARIMDA, affected_qty=2
    )
    request = scrap_request(teknik_client, fault.fault_id, quantity=2)

    response = depo_client.post(f"{SCRAP_URL}/{request['request_id']}/approve", json={})

    assert rule(response) == "BR-01"
    # In production the request's session is closed without a commit (get_db). The tests share
    # one session, so end it the same way; anything the service had committed would survive this.
    db_session.rollback()
    assert db_session.get(FaultReport, fault.fault_id).status == FaultStatus.ONARIMDA
    assert (equipment.stock_qty, equipment.faulty_qty) == (4, 1)
    assert scrap_movements(db_session, equipment.equipment_id) == []
    assert audit_actions(db_session, fault.fault_id) == ["FAULT_SCRAP_REQUESTED"]
    listed = depo_client.get(SCRAP_URL, params={"status": "BEKLIYOR"}).json()
    item = next(row for row in listed if row["request_id"] == request["request_id"])
    assert (item["status"], item["decided_by"], item["decided_at"]) == ("BEKLIYOR", None, None)


def test_scrapped_fault_is_final_and_equipment_cannot_be_assigned(
    teknik_client: ApiClient,
    depo_client: ApiClient,
    db_session: Session,
):
    equipment = make_equipment(db_session, stock_qty=0, faulty_qty=1)
    fault = make_fault_report(
        db_session, equipment=equipment, status=FaultStatus.ONARIMDA, affected_qty=1
    )
    request = scrap_request(teknik_client, fault.fault_id)
    approved = depo_client.post(f"{SCRAP_URL}/{request['request_id']}/approve", json={})
    assert approved.status_code == 200, approved.text

    # BR-14: a Hurda fault never moves again, and no new scrap request can be opened for it.
    assert rule(move(teknik_client, fault.fault_id, "ONARIMDA")) == "BR-14"
    assert rule(move(teknik_client, fault.fault_id, "COZULDU")) == "BR-14"
    again = teknik_client.post(
        f"{URL}/{fault.fault_id}/scrap-requests", json={"quantity": 1, "reason": "Tekrar"}
    )
    assert rule(again) == "BR-14"
    person = make_person(db_session)
    response = depo_client.post(
        "/api/v1/assignments",
        json={"person_id": person.person_id, "equipment_id": equipment.equipment_id, "quantity": 1},
    )
    assert response.status_code == 409
