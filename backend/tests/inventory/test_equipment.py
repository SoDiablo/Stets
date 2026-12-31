"""[L3] #11 - equipment management: counted and serial items (M2-LIN-03, FR-06, BR-02, BR-05).

Acceptance of issue #11:
- an optional initial quantity is recorded as a stock entry (GIRIS) in the same transaction;
  editing never changes stock directly;
- serial items need a unique serial number and hold 0 or 1 unit (D-12); minimum stock >= 0;
- a passive product cannot be assigned (assert_assignable, D-26).
"""

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.core import audit as core_audit
from app.core.audit import AuditAction
from app.core.errors import BusinessRuleError, NotFoundError
from app.core.models import AlertStatus, AuditLog, RoleName
from app.modules.inventory import service
from app.modules.inventory.models import (
    Equipment,
    EquipmentStatus,
    MovementType,
    StockMovement,
    TrackType,
)
from app.modules.inventory.schemas import EquipmentCreate
from tests.clients import ApiClient
from tests.factories import STAFF_ROLES, make_alert, make_category, make_equipment, make_user

URL = "/api/v1/equipment"


def counted_body(category_id: int, **overrides) -> dict:
    body = {
        "name": "Futbol Topu",
        "category_id": category_id,
        "track_type": "SAYIMLI",
        "unit": "adet",
        "min_stock": 10,
    }
    body.update(overrides)
    return body


def serial_body(category_id: int, **overrides) -> dict:
    body = {
        "name": "Kale Filesi",
        "category_id": category_id,
        "track_type": "SERINO",
        "serial_no": "KF-2026-014",
        "unit": "adet",
        "min_stock": 0,
    }
    body.update(overrides)
    return body


def equipment_count(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(Equipment)) or 0


def movements_of(session: Session, equipment_id: int) -> list[StockMovement]:
    statement = select(StockMovement).where(StockMovement.equipment_id == equipment_id)
    return list(session.scalars(statement))


def audit_actions(session: Session, entity_type: str, entity_id: int) -> list[str]:
    statement = (
        select(AuditLog.action)
        .where(AuditLog.entity_type == entity_type, AuditLog.entity_id == entity_id)
        .order_by(AuditLog.audit_id)
    )
    return list(session.scalars(statement))


# --- FR-06: create a counted product ------------------------------------------------------------


def test_at_fr_06_depo_creates_a_counted_product_without_stock(depo_client: ApiClient, db_session):
    category = make_category(db_session, category_name="Toplar")

    response = depo_client.post(URL, json=counted_body(category.category_id))

    assert response.status_code == 201
    body = response.json()
    assert body == {
        "equipment_id": body["equipment_id"],
        "name": "Futbol Topu",
        "category": {"category_id": category.category_id, "category_name": "Toplar"},
        "track_type": "SAYIMLI",
        "serial_no": None,
        "unit": "adet",
        "stock_qty": 0,
        "min_stock": 10,
        "faulty_qty": 0,
        "stock_state": "TUKENDI",
        "status": "AKTIF",
        # [L5] #13: stock 0 <= minimum 10, so the new counted product gets its DUSUK_STOK alert
        # at creation (FR-12, BR-02, D-25).
        "has_open_low_stock_alert": True,
    }
    # No initial quantity: no movement, only the creation audit row.
    assert movements_of(db_session, body["equipment_id"]) == []
    assert audit_actions(db_session, "equipment", body["equipment_id"]) == ["EQUIPMENT_CREATED"]


def test_initial_quantity_is_recorded_as_one_stock_entry(depo_client: ApiClient, db_session):
    category = make_category(db_session)

    response = depo_client.post(URL, json=counted_body(category.category_id, initial_qty=50))

    assert response.status_code == 201
    body = response.json()
    assert (body["stock_qty"], body["stock_state"]) == (50, "YETERLI")
    [movement] = movements_of(db_session, body["equipment_id"])
    assert movement.movement_type == MovementType.GIRIS
    assert movement.quantity == 50
    assert movement.direction is None
    assert movement.user_id == depo_client.user.user_id
    assert movement.note == "Başlangıç miktarı"
    assert movement.movement_date is not None
    assert audit_actions(db_session, "stock_movement", movement.movement_id) == [
        "STOCK_MOVEMENT_CREATED"
    ]
    stored = db_session.get(Equipment, body["equipment_id"])
    db_session.refresh(stored)
    assert stored.stock_qty == 50


def test_initial_quantity_zero_creates_no_movement(depo_client: ApiClient, db_session):
    category = make_category(db_session)

    response = depo_client.post(URL, json=counted_body(category.category_id, initial_qty=0))

    assert response.status_code == 201
    assert movements_of(db_session, response.json()["equipment_id"]) == []


def test_product_and_initial_entry_are_saved_in_one_transaction(db_session, monkeypatch):
    """A failure after the GIRIS row is written leaves nothing behind: nothing is committed
    before the end, so the caller's rollback removes the product and the movement together."""
    actor = make_user(db_session, RoleName.DEPO_SORUMLUSU)
    category = make_category(db_session)
    products_before = equipment_count(db_session)
    real_log = core_audit.log
    commits = []

    def failing_log(session, user_id, action, *args, **kwargs):
        if action == AuditAction.STOCK_MOVEMENT_CREATED:
            raise RuntimeError("audit write failed")
        return real_log(session, user_id, action, *args, **kwargs)

    monkeypatch.setattr(core_audit, "log", failing_log)
    savepoint = db_session.begin_nested()
    monkeypatch.setattr(db_session, "commit", lambda: commits.append(True))
    data = EquipmentCreate(**counted_body(category.category_id, name="Yarım Kayıt", initial_qty=5))

    with pytest.raises(RuntimeError):
        service.create_equipment(db_session, actor, data)
    savepoint.rollback()

    assert commits == []
    assert equipment_count(db_session) == products_before
    assert db_session.scalar(select(Equipment).where(Equipment.name == "Yarım Kayıt")) is None


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"name": None}, "name"),
        ({"name": "   "}, "name"),
        ({"name": "x" * 121}, "name"),
        ({"category_id": None}, "category_id"),
        ({"unit": ""}, "unit"),
        ({"track_type": "KUTU"}, "track_type"),
        ({"initial_qty": -1}, "initial_qty"),
        ({"stock_qty": 5}, "stock_qty"),
    ],
)
def test_invalid_create_body_is_400_with_a_turkish_field_message(
    depo_client: ApiClient, db_session, change, field
):
    category = make_category(db_session)
    body = counted_body(category.category_id)
    body.update(change)
    body = {key: value for key, value in body.items() if value is not None}  # None = field left out
    before = equipment_count(db_session)

    response = depo_client.post(URL, json=body)

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert field in error["details"]["fields"]
    assert equipment_count(db_session) == before


def test_unknown_category_is_400_on_the_category_field(depo_client: ApiClient, db_session):
    response = depo_client.post(URL, json=counted_body(999999))

    assert response.status_code == 400
    assert response.json()["error"]["details"]["fields"] == {"category_id": "Kategori bulunamadı."}


# --- BR-02: minimum stock is a whole number, 0 or more ------------------------------------------


@pytest.mark.parametrize("value", [-1, 2.5, "abc"])
def test_at_br_02_invalid_minimum_stock_is_400(depo_client: ApiClient, db_session, value):
    category = make_category(db_session)

    response = depo_client.post(URL, json=counted_body(category.category_id, min_stock=value))

    assert response.status_code == 400
    assert "min_stock" in response.json()["error"]["details"]["fields"]


def test_at_br_02_minimum_stock_zero_is_accepted(depo_client: ApiClient, db_session):
    category = make_category(db_session)

    response = depo_client.post(URL, json=counted_body(category.category_id, min_stock=0))

    assert response.status_code == 201
    assert response.json()["min_stock"] == 0


# --- BR-05, D-12: serial-numbered units ---------------------------------------------------------


def test_serial_unit_with_initial_quantity_one(depo_client: ApiClient, db_session):
    category = make_category(db_session)

    response = depo_client.post(URL, json=serial_body(category.category_id, initial_qty=1))

    assert response.status_code == 201
    body = response.json()
    assert (body["track_type"], body["serial_no"], body["stock_qty"]) == (
        "SERINO",
        "KF-2026-014",
        1,
    )
    [movement] = movements_of(db_session, body["equipment_id"])
    assert (movement.movement_type, movement.quantity) == (MovementType.GIRIS, 1)


def test_serial_unit_without_initial_quantity_holds_zero(depo_client: ApiClient, db_session):
    category = make_category(db_session)

    response = depo_client.post(URL, json=serial_body(category.category_id))

    assert response.status_code == 201
    assert response.json()["stock_qty"] == 0


@pytest.mark.parametrize(
    ("change", "field", "message"),
    [
        ({"serial_no": None}, "serial_no", "Seri numaralı ürün için seri numarası zorunludur."),
        ({"serial_no": "   "}, "serial_no", "Seri numaralı ürün için seri numarası zorunludur."),
        (
            {"initial_qty": 2},
            "initial_qty",
            "Seri numaralı ürünün başlangıç miktarı 0 veya 1 olabilir.",
        ),
        ({"unit": "çift"}, "unit", 'Seri numaralı ürünün birimi "adet" olmalıdır.'),
    ],
)
def test_serial_rules_are_400_on_their_field(
    depo_client: ApiClient, db_session, change, field, message
):
    category = make_category(db_session)
    before = equipment_count(db_session)

    response = depo_client.post(URL, json=serial_body(category.category_id, **change))

    assert response.status_code == 400
    assert response.json()["error"]["details"]["fields"][field] == message
    assert equipment_count(db_session) == before


def test_counted_product_cannot_have_a_serial_number(depo_client: ApiClient, db_session):
    category = make_category(db_session)

    response = depo_client.post(URL, json=counted_body(category.category_id, serial_no="SN-1"))

    assert response.status_code == 400
    assert response.json()["error"]["details"]["fields"] == {
        "serial_no": "Sayımlı üründe seri numarası girilmez."
    }


@pytest.mark.parametrize(
    ("existing", "new"),
    [("KF-2026-014", "KF-2026-014"), ("kf-2026-014", "KF-2026-014"), ("İP-01", "ip-01")],
)
def test_at_br_05_duplicate_serial_number_is_409(depo_client: ApiClient, db_session, existing, new):
    category = make_category(db_session)
    make_equipment(db_session, category, serial=True, serial_no=existing)
    before = equipment_count(db_session)

    response = depo_client.post(URL, json=serial_body(category.category_id, serial_no=new))

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "CONFLICT"
    assert error["details"]["fields"] == {"serial_no": "Bu seri numarası başka bir üründe kayıtlı."}
    assert equipment_count(db_session) == before


def test_database_keeps_a_serial_unit_at_zero_or_one(db_session):
    # D-12, second guard after the service: the CHECK constraint rejects stock 2 for SERINO.
    # (MySQL reports a CHECK violation, error 3819, as an OperationalError.)
    savepoint = db_session.begin_nested()
    with pytest.raises(DBAPIError, match="track_type_serial_no"):
        make_equipment(db_session, serial=True, stock_qty=2)
    savepoint.rollback()


# --- FR-06: read --------------------------------------------------------------------------------


def test_member_cannot_read_the_equipment_list(client_as, db_session):
    """P3-F0: members (UYE) are not among the equipment readers (api-contracts §4)."""
    member = client_as(RoleName.UYE)

    assert member.get(URL).status_code == 403


@pytest.mark.parametrize("role_client", STAFF_ROLES, indirect=True)
def test_every_role_reads_the_list_and_the_detail(role_client: ApiClient, db_session):
    ball = make_equipment(db_session, name="Basketbol Topu", stock_qty=10, min_stock=10)

    listed = role_client.get(URL, params={"page_size": 100})
    detail = role_client.get(f"{URL}/{ball.equipment_id}")

    assert listed.status_code == 200
    assert ball.equipment_id in [item["equipment_id"] for item in listed.json()["items"]]
    assert detail.status_code == 200
    assert detail.json()["stock_state"] == "DUSUK"


def test_list_is_paged_sorted_by_name_and_filtered(depo_client: ApiClient, db_session):
    category = make_category(db_session)
    other = make_category(db_session)
    make_equipment(db_session, category, name="Zemin Konisi")
    make_equipment(db_session, category, name="Antrenman Yeleği")
    make_equipment(db_session, category, name="Çubuk", status=EquipmentStatus.PASIF)
    make_equipment(db_session, other, name="Forma")
    unit = make_equipment(db_session, category, serial=True, name="Kale Filesi")

    by_category = depo_client.get(URL, params={"category_id": category.category_id}).json()
    active = depo_client.get(
        URL, params={"category_id": category.category_id, "status": "AKTIF"}
    ).json()
    serial = depo_client.get(
        URL, params={"category_id": category.category_id, "track_type": "SERINO"}
    ).json()
    first_page = depo_client.get(
        URL, params={"category_id": category.category_id, "page_size": 2}
    ).json()

    # Turkish collation order: Ç comes after C and before D.
    assert [item["name"] for item in by_category["items"]] == [
        "Antrenman Yeleği",
        "Çubuk",
        "Kale Filesi",
        "Zemin Konisi",
    ]
    assert by_category["total"] == 4
    assert "Çubuk" not in [item["name"] for item in active["items"]]
    assert [item["equipment_id"] for item in serial["items"]] == [unit.equipment_id]
    assert (first_page["total"], first_page["page_size"], len(first_page["items"])) == (4, 2, 2)


def test_stock_state_follows_stock_and_minimum(depo_client: ApiClient, db_session):
    empty = make_equipment(db_session, stock_qty=0, min_stock=0)
    at_minimum = make_equipment(db_session, stock_qty=4, min_stock=4)
    enough = make_equipment(db_session, stock_qty=5, min_stock=4)

    states = [
        depo_client.get(f"{URL}/{item.equipment_id}").json()["stock_state"]
        for item in (empty, at_minimum, enough)
    ]

    assert states == ["TUKENDI", "DUSUK", "YETERLI"]


def test_open_low_stock_alert_is_shown(depo_client: ApiClient, db_session):
    flagged = make_equipment(db_session, stock_qty=1, min_stock=5)
    make_alert(db_session, equipment_id=flagged.equipment_id)
    resolved = make_equipment(db_session, stock_qty=1, min_stock=5)
    make_alert(db_session, equipment_id=resolved.equipment_id, status=AlertStatus.COZULDU)

    assert depo_client.get(f"{URL}/{flagged.equipment_id}").json()["has_open_low_stock_alert"]
    assert not depo_client.get(f"{URL}/{resolved.equipment_id}").json()["has_open_low_stock_alert"]


def test_inventory_never_returns_assigned_quantities(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session)

    body = depo_client.get(f"{URL}/{ball.equipment_id}").json()

    assert not any("assign" in key for key in body)


def test_unknown_product_is_404(depo_client: ApiClient):
    response = depo_client.get(f"{URL}/999999")

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Ürün bulunamadı."


def test_reading_needs_a_session(client: ApiClient):
    assert client.get(URL).status_code == 401


# --- FR-06: edit (never the stock) --------------------------------------------------------------


def test_at_fr_06_depo_edits_the_descriptive_fields(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session, name="Top", unit="adet", min_stock=2, stock_qty=10)
    new_category = make_category(db_session, category_name="Toplar")

    response = depo_client.patch(
        f"{URL}/{ball.equipment_id}",
        json={
            "name": "Futbol Topu",
            "category_id": new_category.category_id,
            "unit": "kutu",
            "min_stock": 12,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert (body["name"], body["unit"], body["min_stock"]) == ("Futbol Topu", "kutu", 12)
    assert body["category"] == {"category_id": new_category.category_id, "category_name": "Toplar"}
    assert (body["stock_qty"], body["stock_state"]) == (10, "DUSUK")
    assert movements_of(db_session, ball.equipment_id) == []
    assert audit_actions(db_session, "equipment", ball.equipment_id) == ["EQUIPMENT_UPDATED"]


def test_edit_changes_only_the_fields_that_are_sent(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session, name="Futbol Topu", min_stock=3)

    response = depo_client.patch(f"{URL}/{ball.equipment_id}", json={"min_stock": 0})

    assert response.status_code == 200
    assert (response.json()["name"], response.json()["min_stock"]) == ("Futbol Topu", 0)


@pytest.mark.parametrize(
    "body", [{"stock_qty": 99}, {"faulty_qty": 0}, {"track_type": "SERINO"}, {"serial_no": "X"}]
)
def test_at_fr_06_editing_never_changes_stock_or_the_tracking(
    depo_client: ApiClient, db_session, body
):
    ball = make_equipment(db_session, stock_qty=7)

    response = depo_client.patch(f"{URL}/{ball.equipment_id}", json=body)

    assert response.status_code == 400
    assert next(iter(body)) in response.json()["error"]["details"]["fields"]
    db_session.refresh(ball)
    assert (ball.stock_qty, ball.track_type, ball.serial_no) == (7, TrackType.SAYIMLI, None)
    assert movements_of(db_session, ball.equipment_id) == []


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"name": None}, "name"),
        ({"unit": None}, "unit"),
        ({"min_stock": None}, "min_stock"),
        ({"min_stock": -1}, "min_stock"),
        ({"min_stock": 2.5}, "min_stock"),
        ({"category_id": 999999}, "category_id"),
    ],
)
def test_invalid_edit_is_400(depo_client: ApiClient, db_session, body, field):
    ball = make_equipment(db_session, name="Futbol Topu", min_stock=3)

    response = depo_client.patch(f"{URL}/{ball.equipment_id}", json=body)

    assert response.status_code == 400
    assert field in response.json()["error"]["details"]["fields"]
    db_session.refresh(ball)
    assert (ball.name, ball.min_stock) == ("Futbol Topu", 3)


def test_serial_unit_keeps_the_unit_adet(depo_client: ApiClient, db_session):
    unit = make_equipment(db_session, serial=True)

    response = depo_client.patch(f"{URL}/{unit.equipment_id}", json={"unit": "kutu"})

    assert response.status_code == 400
    assert response.json()["error"]["details"]["fields"] == {
        "unit": 'Seri numaralı ürünün birimi "adet" olmalıdır.'
    }


def test_editing_an_unknown_product_is_404(depo_client: ApiClient):
    assert depo_client.patch(f"{URL}/999999", json={"name": "Yok"}).status_code == 404


def test_an_edit_without_changes_writes_no_audit_row(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session, name="Futbol Topu")

    response = depo_client.patch(f"{URL}/{ball.equipment_id}", json={"name": "Futbol Topu"})

    assert response.status_code == 200
    assert audit_actions(db_session, "equipment", ball.equipment_id) == []


# --- FR-06: passivate / activate ----------------------------------------------------------------


def test_at_fr_06_depo_makes_a_product_passive_and_active_again(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session)
    url = f"{URL}/{ball.equipment_id}/status"

    passive = depo_client.patch(url, json={"status": "PASIF"})
    active = depo_client.patch(url, json={"status": "AKTIF"})

    assert (passive.status_code, passive.json()["status"]) == (200, "PASIF")
    assert (active.status_code, active.json()["status"]) == (200, "AKTIF")
    assert audit_actions(db_session, "equipment", ball.equipment_id) == [
        "EQUIPMENT_STATUS_CHANGED",
        "EQUIPMENT_STATUS_CHANGED",
    ]


def test_setting_the_same_status_is_400(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session)

    response = depo_client.patch(f"{URL}/{ball.equipment_id}/status", json={"status": "AKTIF"})

    assert response.status_code == 400
    assert response.json()["error"]["details"]["fields"] == {"status": "Ürün zaten bu durumda."}


@pytest.mark.parametrize("value", ["HURDA", "SILINDI", None])
def test_only_aktif_and_pasif_can_be_set(depo_client: ApiClient, db_session, value):
    ball = make_equipment(db_session)

    response = depo_client.patch(f"{URL}/{ball.equipment_id}/status", json={"status": value})

    assert response.status_code == 400
    db_session.refresh(ball)
    assert ball.status == EquipmentStatus.AKTIF


def test_a_scrapped_unit_stays_scrapped(depo_client: ApiClient, db_session):
    unit = make_equipment(db_session, serial=True, status=EquipmentStatus.HURDA, stock_qty=0)

    response = depo_client.patch(f"{URL}/{unit.equipment_id}/status", json={"status": "AKTIF"})

    assert response.status_code == 409
    assert response.json()["error"]["rule"] == "BR-14"
    db_session.refresh(unit)
    assert unit.status == EquipmentStatus.HURDA


# --- Roles (FR-03) and no delete ----------------------------------------------------------------


@pytest.mark.parametrize(
    "role_client", [RoleName.YONETICI, RoleName.TEKNIK_PERSONEL], indirect=True
)
def test_other_roles_cannot_create_edit_or_passivate(role_client: ApiClient, db_session):
    category = make_category(db_session)
    ball = make_equipment(db_session, category, name="Futbol Topu")

    created = role_client.post(URL, json=counted_body(category.category_id, name="Yeni"))
    edited = role_client.patch(f"{URL}/{ball.equipment_id}", json={"name": "Değişti"})
    passive = role_client.patch(f"{URL}/{ball.equipment_id}/status", json={"status": "PASIF"})

    assert (created.status_code, edited.status_code, passive.status_code) == (403, 403, 403)
    db_session.refresh(ball)
    assert (ball.name, ball.status) == ("Futbol Topu", EquipmentStatus.AKTIF)


def test_products_cannot_be_deleted(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session)

    response = depo_client.delete(f"{URL}/{ball.equipment_id}")

    assert response.status_code == 405
    assert db_session.get(Equipment, ball.equipment_id) is not None


# --- Functions other modules call: get_equipment, get_available_qty, assert_assignable ---------


def test_get_equipment_returns_the_row_whatever_its_status(db_session):
    unit = make_equipment(db_session, serial=True, status=EquipmentStatus.HURDA, stock_qty=0)

    assert service.get_equipment(db_session, unit.equipment_id) is unit


@pytest.mark.parametrize(
    "call",
    [
        lambda s: service.get_equipment(s, 999999),
        lambda s: service.get_available_qty(s, 999999),
        lambda s: service.assert_assignable(s, 999999, 1),
    ],
    ids=["get_equipment", "get_available_qty", "assert_assignable"],
)
def test_unknown_equipment_is_not_found(db_session, call):
    with pytest.raises(NotFoundError):
        call(db_session)


def test_available_quantity_never_counts_faulty_units(db_session):
    # BR-10, D-04: stock_qty is the usable stock; faulty units are held apart.
    ball = make_equipment(db_session, stock_qty=8, faulty_qty=3)

    assert service.get_available_qty(db_session, ball.equipment_id) == 8


def test_assignable_product_passes(db_session):
    ball = make_equipment(db_session, stock_qty=5)
    unit = make_equipment(db_session, serial=True, stock_qty=1)

    assert service.assert_assignable(db_session, ball.equipment_id, 5) is None
    assert service.assert_assignable(db_session, unit.equipment_id, 1) is None


def rule_of(db_session, equipment: Equipment, qty: int) -> tuple[str, str]:
    with pytest.raises(BusinessRuleError) as raised:
        service.assert_assignable(db_session, equipment.equipment_id, qty)
    return raised.value.rule, raised.value.message


def test_at_fr_06_a_passive_product_cannot_be_assigned(db_session):
    ball = make_equipment(db_session, status=EquipmentStatus.PASIF, stock_qty=10)

    assert rule_of(db_session, ball, 1) == ("FR-06", "Pasif ürün zimmetlenemez.")


def test_a_scrapped_unit_cannot_be_assigned(db_session):
    unit = make_equipment(db_session, serial=True, status=EquipmentStatus.HURDA, stock_qty=0)

    assert rule_of(db_session, unit, 1) == ("BR-14", "Hurdaya ayrılmış ürün zimmetlenemez.")


@pytest.mark.parametrize("qty", [2, 0])
def test_a_serial_unit_is_assigned_one_at_a_time(db_session, qty):
    unit = make_equipment(db_session, serial=True, stock_qty=1)

    assert rule_of(db_session, unit, qty)[0] == "BR-05"


def test_more_than_the_usable_stock_cannot_be_assigned(db_session):
    ball = make_equipment(db_session, stock_qty=3, faulty_qty=5)

    with pytest.raises(BusinessRuleError) as raised:
        service.assert_assignable(db_session, ball.equipment_id, 4)

    assert raised.value.rule == "BR-04"
    assert raised.value.message == "Zimmet miktarı kullanılabilir stoktan fazla olamaz."
    assert raised.value.details == {"available": 3, "requested": 4}


def test_checks_run_in_the_d26_order(db_session):
    # Passive serial unit with no stock and qty 2: every rule fails, the status rule wins.
    passive = make_equipment(db_session, serial=True, status=EquipmentStatus.PASIF, stock_qty=0)
    # Active serial unit with no stock and qty 2: BR-05 is checked before BR-04.
    empty_unit = make_equipment(db_session, serial=True, stock_qty=0)

    assert rule_of(db_session, passive, 2)[0] == "FR-06"
    assert rule_of(db_session, empty_unit, 2)[0] == "BR-05"
    assert rule_of(db_session, empty_unit, 1)[0] == "BR-04"


def test_assert_assignable_changes_nothing(db_session):
    ball = make_equipment(db_session, stock_qty=5)

    service.assert_assignable(db_session, ball.equipment_id, 2)

    db_session.refresh(ball)
    assert ball.stock_qty == 5
    assert movements_of(db_session, ball.equipment_id) == []
