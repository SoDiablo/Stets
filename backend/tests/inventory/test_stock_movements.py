"""[L4] #12 - stock entry, withdrawal, correction and movement history (M2-LIN-04).

FR-08 (every movement with date, quantity, user, note), FR-09 (movement and stock in one
transaction), FR-10 / BR-01 (never below zero, also with two withdrawals at the same moment),
D-04 (direction only for DUZELTME), P-07 (a DUZELTME needs a note), audit STOCK_MOVEMENT_CREATED,
and stats(session) for the dashboard.
"""

import threading
from collections.abc import Iterator
from datetime import datetime
from types import SimpleNamespace

import pytest
from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import BusinessRuleError
from app.core.models import AuditLog, RoleName, User
from app.modules.inventory import service
from app.modules.inventory.models import (
    Equipment,
    EquipmentStatus,
    MovementDirection,
    MovementType,
    StockMovement,
)
from app.modules.inventory.schemas import StockMovementCreate
from tests.clients import ApiClient
from tests.factories import make_category, make_equipment, make_stock_movement, make_user
from tests.integration.stock_consistency import stock_mismatches

URL = "/api/v1/stock-movements"


def history_url(equipment_id: int) -> str:
    return f"/api/v1/equipment/{equipment_id}/movements"


def movements_of(session: Session, equipment_id: int) -> list[StockMovement]:
    statement = (
        select(StockMovement)
        .where(StockMovement.equipment_id == equipment_id)
        .order_by(StockMovement.movement_id)
    )
    return list(session.scalars(statement))


def stock_of(session: Session, equipment: Equipment) -> int:
    session.refresh(equipment)
    return equipment.stock_qty


def move(client: ApiClient, equipment: Equipment, movement_type: str, quantity, **extra):
    return client.post(
        URL,
        json={
            "equipment_id": equipment.equipment_id,
            "movement_type": movement_type,
            "quantity": quantity,
            **extra,
        },
    )


# --- FR-08 / FR-09: Giriş, Çıkış, Düzeltme ------------------------------------------------------


def test_at_fr_08_stock_entry_saves_the_movement_and_raises_stock(
    depo_client: ApiClient, db_session
):
    ball = make_equipment(db_session, name="Futbol Topu", stock_qty=50, min_stock=10)

    response = move(depo_client, ball, "GIRIS", 12, note="  Yeni   sevkiyat ")

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"movement", "equipment"}
    movement = body["movement"]
    assert movement["equipment_id"] == ball.equipment_id
    assert movement["equipment_name"] == "Futbol Topu"
    assert movement["movement_type"] == "GIRIS"
    assert movement["direction"] is None
    assert movement["quantity"] == 12
    assert movement["user_id"] == depo_client.user.user_id
    assert movement["user_name"] == depo_client.user.full_name
    assert movement["note"] == "Yeni sevkiyat"
    assert movement["movement_date"].endswith("Z")
    assert (body["equipment"]["stock_qty"], body["equipment"]["stock_state"]) == (62, "YETERLI")
    assert stock_of(db_session, ball) == 62
    [row] = movements_of(db_session, ball.equipment_id)
    assert (row.movement_type, row.quantity, row.user_id) == (
        MovementType.GIRIS,
        12,
        depo_client.user.user_id,
    )


def test_every_movement_writes_one_audit_row(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session, stock_qty=10)

    entry = move(depo_client, ball, "GIRIS", 2).json()["movement"]
    correction = move(
        depo_client, ball, "DUZELTME", 1, direction="EKSI", note="Sayım farkı"
    ).json()["movement"]

    for movement, extra in ((entry, {}), (correction, {"direction": "EKSI"})):
        [log] = db_session.scalars(
            select(AuditLog).where(
                AuditLog.entity_type == "stock_movement",
                AuditLog.entity_id == movement["movement_id"],
            )
        )
        assert log.action == "STOCK_MOVEMENT_CREATED"
        assert log.user_id == depo_client.user.user_id
        assert log.details == {
            "equipment_id": ball.equipment_id,
            "movement_type": movement["movement_type"],
            "quantity": movement["quantity"],
            **extra,
        }


def test_at_fr_10_withdrawing_the_whole_stock_leaves_tukendi(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session, stock_qty=5, min_stock=2)

    response = move(depo_client, ball, "CIKIS", 5)

    assert response.status_code == 201
    assert (
        response.json()["equipment"]["stock_qty"],
        response.json()["equipment"]["stock_state"],
    ) == (
        0,
        "TUKENDI",
    )


def test_at_fr_10_withdrawing_more_than_the_stock_is_409_br_01(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session, stock_qty=5)

    response = move(depo_client, ball, "CIKIS", 6)

    assert response.status_code == 409
    error = response.json()["error"]
    assert (error["code"], error["rule"]) == ("BUSINESS_RULE", "BR-01")
    assert error["message"] == "Mevcut stoktan fazla çıkış yapılamaz."
    assert error["details"] == {"available": 5, "requested": 6}
    assert stock_of(db_session, ball) == 5
    assert movements_of(db_session, ball.equipment_id) == []


@pytest.mark.parametrize(("direction", "expected"), [("ARTI", 13), ("EKSI", 7)])
def test_correction_moves_stock_in_its_direction(
    depo_client: ApiClient, db_session, direction, expected
):
    ball = make_equipment(db_session, stock_qty=10)

    response = move(depo_client, ball, "DUZELTME", 3, direction=direction, note="Sayım farkı")

    assert response.status_code == 201
    assert response.json()["movement"]["direction"] == direction
    assert stock_of(db_session, ball) == expected
    [row] = movements_of(db_session, ball.equipment_id)
    assert (row.direction, row.quantity, row.note) == (
        MovementDirection(direction),
        3,
        "Sayım farkı",
    )


def test_at_br_01_a_downward_correction_cannot_go_below_zero(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session, stock_qty=2)

    response = move(depo_client, ball, "DUZELTME", 3, direction="EKSI", note="Kayıp")

    assert response.status_code == 409
    assert response.json()["error"]["rule"] == "BR-01"
    assert stock_of(db_session, ball) == 2


@pytest.mark.parametrize(
    ("body", "field", "message"),
    [
        (
            {"movement_type": "DUZELTME", "quantity": 1, "note": "Sayım"},
            "direction",
            "Düzeltme için yön seçin (artır veya azalt).",
        ),
        (
            {"movement_type": "DUZELTME", "quantity": 1, "direction": "ARTI"},
            "note",
            "Düzeltme için açıklama zorunludur.",
        ),
        (
            {"movement_type": "DUZELTME", "quantity": 1, "direction": "ARTI", "note": "   "},
            "note",
            "Düzeltme için açıklama zorunludur.",
        ),
        (
            {"movement_type": "GIRIS", "quantity": 1, "direction": "ARTI"},
            "direction",
            "Yön yalnız stok düzeltmesinde seçilir.",
        ),
    ],
)
def test_direction_and_note_rules_are_400_on_their_field(
    depo_client: ApiClient, db_session, body, field, message
):
    ball = make_equipment(db_session, stock_qty=10)

    response = depo_client.post(URL, json={"equipment_id": ball.equipment_id, **body})

    assert response.status_code == 400
    assert response.json()["error"]["details"]["fields"][field] == message
    assert movements_of(db_session, ball.equipment_id) == []


@pytest.mark.parametrize(
    ("change", "field"),
    [
        ({"quantity": 0}, "quantity"),
        ({"quantity": -1}, "quantity"),
        ({"quantity": 2.5}, "quantity"),
        ({"quantity": "abc"}, "quantity"),
        ({"movement_type": "ZIMMET"}, "movement_type"),
        ({"movement_type": "IADE"}, "movement_type"),
        ({"movement_type": "ARIZA"}, "movement_type"),
        ({"movement_type": "HURDA"}, "movement_type"),
        ({"note": "x" * 501}, "note"),
        ({"user_id": 1}, "user_id"),
    ],
)
def test_invalid_body_is_400_and_changes_nothing(depo_client: ApiClient, db_session, change, field):
    ball = make_equipment(db_session, stock_qty=10)
    body = {"equipment_id": ball.equipment_id, "movement_type": "GIRIS", "quantity": 1, **change}

    response = depo_client.post(URL, json=body)

    assert response.status_code == 400
    assert field in response.json()["error"]["details"]["fields"]
    assert stock_of(db_session, ball) == 10
    assert movements_of(db_session, ball.equipment_id) == []


def test_unknown_product_is_400_on_the_product_field(depo_client: ApiClient):
    response = depo_client.post(
        URL, json={"equipment_id": 999999, "movement_type": "GIRIS", "quantity": 1}
    )

    assert response.status_code == 400
    assert response.json()["error"]["details"]["fields"] == {"equipment_id": "Ürün bulunamadı."}


# --- FR-06, D-12: passive products and serial units ---------------------------------------------


def test_at_fr_06_no_stock_exit_from_a_passive_product(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session, stock_qty=10, status=EquipmentStatus.PASIF)

    exit_ = move(depo_client, ball, "CIKIS", 1)
    entry = move(depo_client, ball, "GIRIS", 1)

    assert exit_.status_code == 409
    assert exit_.json()["error"]["rule"] == "FR-06"
    assert exit_.json()["error"]["message"] == "Pasif üründen stok çıkışı yapılamaz."
    assert entry.status_code == 201
    assert stock_of(db_session, ball) == 11


def test_a_serial_unit_holds_at_most_one(depo_client: ApiClient, db_session):
    in_stock = make_equipment(db_session, serial=True, stock_qty=1)
    out = make_equipment(db_session, serial=True, stock_qty=0)

    second = move(depo_client, in_stock, "GIRIS", 1)
    first = move(depo_client, out, "GIRIS", 1)
    two = move(depo_client, out, "DUZELTME", 1, direction="ARTI", note="Sayım")
    withdrawal = move(depo_client, in_stock, "CIKIS", 1)

    assert second.status_code == 409
    assert second.json()["error"]["rule"] == "BR-05"
    assert first.status_code == 201
    assert two.status_code == 409  # `out` now holds 1
    assert withdrawal.status_code == 201
    assert (stock_of(db_session, in_stock), stock_of(db_session, out)) == (0, 1)


# --- Roles and no update / delete ---------------------------------------------------------------


@pytest.mark.parametrize(
    "role_client", [RoleName.YONETICI, RoleName.TEKNIK_PERSONEL], indirect=True
)
def test_only_the_depo_sorumlusu_enters_movements(role_client: ApiClient, db_session):
    ball = make_equipment(db_session, stock_qty=10)

    response = move(role_client, ball, "GIRIS", 1)

    assert response.status_code == 403
    assert stock_of(db_session, ball) == 10


def test_history_is_for_yonetici_and_depo_only(client_as, db_session):
    ball = make_equipment(db_session)

    for role, allowed in (
        (RoleName.YONETICI, 200),
        (RoleName.DEPO_SORUMLUSU, 200),
        (RoleName.TEKNIK_PERSONEL, 403),
    ):
        api = client_as(role)
        assert api.get(URL).status_code == allowed, role
        assert api.get(history_url(ball.equipment_id)).status_code == allowed, role


def test_movements_cannot_be_deleted(depo_client: ApiClient):
    response = depo_client.delete(URL)

    assert response.status_code == 405


# --- FR-08: history -----------------------------------------------------------------------------


def test_history_of_one_product_is_newest_first(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session, stock_qty=10)
    other = make_equipment(db_session, stock_qty=10)
    for movement_type, quantity in (("GIRIS", 5), ("CIKIS", 2), ("GIRIS", 1)):
        move(depo_client, ball, movement_type, quantity)
    move(depo_client, other, "GIRIS", 7)

    body = depo_client.get(history_url(ball.equipment_id)).json()

    assert body["total"] == 3
    assert [(m["movement_type"], m["quantity"]) for m in body["items"]] == [
        ("GIRIS", 1),
        ("CIKIS", 2),
        ("GIRIS", 5),
    ]
    assert {m["equipment_id"] for m in body["items"]} == {ball.equipment_id}


def test_history_filters_by_type_and_local_day(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session)
    user = make_user(db_session, RoleName.DEPO_SORUMLUSU)
    # 11.12 22:30 UTC is already 12.12 01:30 in Istanbul (UTC+3).
    late = make_stock_movement(
        db_session, ball, user, movement_date=datetime(2026, 12, 11, 22, 30), quantity=3
    )
    early = make_stock_movement(
        db_session,
        ball,
        user,
        movement_type=MovementType.CIKIS,
        movement_date=datetime(2026, 12, 11, 8, 0),
        quantity=1,
    )

    def ids(**params) -> list[int]:
        items = depo_client.get(history_url(ball.equipment_id), params=params).json()["items"]
        return [m["movement_id"] for m in items]

    assert ids(date_from="2026-12-12", date_to="2026-12-12") == [late.movement_id]
    assert ids(date_from="2026-12-11", date_to="2026-12-11") == [early.movement_id]
    assert ids(movement_type="CIKIS") == [early.movement_id]
    assert ids() == [late.movement_id, early.movement_id]


def test_end_date_before_start_date_is_400(depo_client: ApiClient):
    response = depo_client.get(URL, params={"date_from": "2026-12-12", "date_to": "2026-12-11"})

    assert response.status_code == 400
    assert "date_to" in response.json()["error"]["details"]["fields"]


def test_history_of_an_unknown_product_is_404(depo_client: ApiClient):
    assert depo_client.get(history_url(999999)).status_code == 404


def test_all_movements_list_filters_and_pages(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session, stock_qty=20)
    for quantity in (1, 2, 3):
        move(depo_client, ball, "CIKIS", quantity)

    page = depo_client.get(
        URL, params={"equipment_id": ball.equipment_id, "page_size": 2, "page": 2}
    ).json()

    assert (page["total"], page["page"], page["page_size"]) == (3, 2, 2)
    assert [m["quantity"] for m in page["items"]] == [1]


def test_stock_always_equals_the_recorded_movements(depo_client: ApiClient, db_session):
    # Products created through the API start from 0 with a GIRIS (D-04 consistency check, K2).
    category = make_category(db_session)
    created = depo_client.post(
        "/api/v1/equipment",
        json={
            "name": "Antrenman Konisi",
            "category_id": category.category_id,
            "track_type": "SAYIMLI",
            "unit": "adet",
            "min_stock": 5,
            "initial_qty": 40,
        },
    ).json()
    cone = db_session.get(Equipment, created["equipment_id"])
    move(depo_client, cone, "CIKIS", 15)
    move(depo_client, cone, "GIRIS", 4)
    move(depo_client, cone, "DUZELTME", 2, direction="EKSI", note="Kırık")
    move(depo_client, cone, "CIKIS", 99)  # refused, changes nothing

    assert stock_of(db_session, cone) == 27
    assert stock_mismatches(db_session, [cone.equipment_id]) == []


# --- FR-09: one transaction, and BR-01 with two withdrawals at the same moment ------------------
#
# These two tests need real commits on separate connections, so they use their own rows and
# remove them afterwards (the other tests run inside one rolled-back transaction).


@pytest.fixture
def committed_product(migrated_engine: Engine) -> Iterator[SimpleNamespace]:
    make_session = sessionmaker(bind=migrated_engine, expire_on_commit=False)
    with make_session() as session:
        user = make_user(session, RoleName.DEPO_SORUMLUSU)
        category = make_category(session)
        equipment = make_equipment(session, category, stock_qty=5, min_stock=0)
        session.commit()
        rows = SimpleNamespace(
            user_id=user.user_id,
            category_id=category.category_id,
            equipment_id=equipment.equipment_id,
            make_session=make_session,
        )
    yield rows
    with migrated_engine.begin() as connection:
        ids = {"u": rows.user_id, "c": rows.category_id, "e": rows.equipment_id}
        connection.execute(text("DELETE FROM audit_logs WHERE user_id = :u"), ids)
        connection.execute(text("DELETE FROM stock_movements WHERE equipment_id = :e"), ids)
        connection.execute(text("DELETE FROM equipment WHERE equipment_id = :e"), ids)
        connection.execute(text("DELETE FROM categories WHERE category_id = :c"), ids)
        connection.execute(text("DELETE FROM users WHERE user_id = :u"), ids)


def committed_state(rows: SimpleNamespace) -> tuple[int, int]:
    with rows.make_session() as session:
        stock = session.scalar(
            select(Equipment.stock_qty).where(Equipment.equipment_id == rows.equipment_id)
        )
        count = session.scalar(
            select(func.count()).where(StockMovement.equipment_id == rows.equipment_id)
        )
    return stock, count


def withdrawal(rows: SimpleNamespace, quantity: int) -> StockMovementCreate:
    return StockMovementCreate(
        equipment_id=rows.equipment_id, movement_type=MovementType.CIKIS, quantity=quantity
    )


def test_at_fr_09_a_failure_after_the_insert_leaves_movement_and_stock_unchanged(
    committed_product: SimpleNamespace,
):
    rows = committed_product
    with rows.make_session() as session:
        actor = session.get(User, rows.user_id)

        def failing_commit():
            # By now the movement row and the new stock are written (flushed) in the open
            # transaction; the commit fails.
            raise RuntimeError("commit failed")

        session.commit = failing_commit
        with pytest.raises(RuntimeError):
            service.create_stock_movement(session, actor, withdrawal(rows, 2))
        session.rollback()

    assert committed_state(rows) == (5, 0)


def test_at_br_01_two_parallel_withdrawals_cannot_take_more_than_the_stock(
    committed_product: SimpleNamespace,
):
    rows = committed_product
    start = threading.Barrier(2)
    results: list[str] = []
    failures: list[BaseException] = []

    def withdraw() -> None:
        try:
            with rows.make_session() as session:
                actor = session.get(User, rows.user_id)
                start.wait(timeout=10)
                try:
                    service.create_stock_movement(session, actor, withdrawal(rows, 4))
                    results.append("ok")
                except BusinessRuleError as refused:
                    session.rollback()
                    results.append(refused.rule or "")
        except BaseException as error:  # noqa: BLE001 - reported to the test thread below
            failures.append(error)

    threads = [threading.Thread(target=withdraw) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)

    assert failures == []
    # Stock 5, two withdrawals of 4: the row lock makes the second one see stock 1.
    assert sorted(results) == ["BR-01", "ok"]
    assert committed_state(rows) == (1, 1)


# --- stats(session) for the dashboard (FR-38) ---------------------------------------------------


DIRECT_SQL = {
    "total_products": "SELECT COUNT(*) FROM equipment WHERE status = 'AKTIF'",
    "warehouse_and_faulty_qty": (
        "SELECT COALESCE(SUM(stock_qty + faulty_qty), 0) FROM equipment WHERE status = 'AKTIF'"
    ),
    "low_stock_products": (
        "SELECT COUNT(*) FROM equipment WHERE status = 'AKTIF'"
        " AND track_type = 'SAYIMLI' AND stock_qty <= min_stock"
    ),
}


def direct_counts(session: Session) -> dict[str, int]:
    """The same figures counted independently with plain SQL (issue #12 checklist)."""
    return {key: int(session.scalar(text(sql))) for key, sql in DIRECT_SQL.items()}


def test_stats_equal_a_direct_sql_count(db_session):
    make_equipment(db_session, stock_qty=50, min_stock=10, faulty_qty=2)  # enough
    make_equipment(db_session, stock_qty=10, min_stock=10)  # at the minimum: low
    make_equipment(db_session, stock_qty=0, min_stock=0)  # 0 <= 0: low (D-25)
    make_equipment(db_session, serial=True, stock_qty=0, min_stock=0)  # serial: never low
    make_equipment(db_session, stock_qty=1, min_stock=5, status=EquipmentStatus.PASIF)  # passive

    assert service.stats(db_session) == direct_counts(db_session)


def test_stats_count_only_active_products_and_counted_low_stock(db_session):
    before = service.stats(db_session)
    make_equipment(db_session, stock_qty=8, min_stock=10, faulty_qty=3)
    make_equipment(db_session, serial=True, stock_qty=0, faulty_qty=1, min_stock=0)
    make_equipment(db_session, stock_qty=100, min_stock=200, status=EquipmentStatus.PASIF)
    make_equipment(db_session, serial=True, stock_qty=0, status=EquipmentStatus.HURDA)

    after = service.stats(db_session)

    assert after["total_products"] - before["total_products"] == 2
    assert after["warehouse_and_faulty_qty"] - before["warehouse_and_faulty_qty"] == 8 + 3 + 1
    assert after["low_stock_products"] - before["low_stock_products"] == 1


def test_dashboard_uses_the_real_inventory_stats(yonetici_client: ApiClient, db_session):
    make_equipment(db_session, stock_qty=1, min_stock=3)

    body = yonetici_client.get("/api/v1/dashboard/summary").json()

    expected = direct_counts(db_session)
    assert body["total_products"] == expected["total_products"]
    assert body["low_stock_products"] == expected["low_stock_products"]
