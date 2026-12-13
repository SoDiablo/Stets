"""[L5] #13 - low-stock alert for counted items (M2-LIN-05; FR-12, FR-13 data, FR-14, FR-15,
BR-02, BR-03, D-25).

The private helper `_check_low_stock` (built in [L7] #15) now also runs after manual movements
(GIRIS / CIKIS / DUZELTME), after product creation (agreed with Lina) and after `min_stock`
edits. Counted (SAYIMLI) products only. Option A (agreed with Lina): a DUSUK_STOK alert is
raised when a product *becomes* low (above the minimum -> at or below it, also 0 <= 0), using
the state read under the equipment row lock; `stock_qty > min_stock` resolves it (COZULDU).
So there is never a second open alert per product, also with two withdrawals at the same
moment, and two different products going low together do not block each other.
"""

import contextlib
import threading
from collections.abc import Iterator
from types import SimpleNamespace

import pytest
from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.models import Alert, AlertStatus, AlertType, RoleName, User
from app.modules.inventory import service
from app.modules.inventory.models import Equipment, MovementType, StockMovement
from app.modules.inventory.schemas import StockMovementCreate
from tests.clients import ApiClient
from tests.factories import make_alert, make_category, make_equipment, make_user

MOVEMENTS = "/api/v1/stock-movements"
EQUIPMENT = "/api/v1/equipment"
OPEN = (AlertStatus.ACIK, AlertStatus.OKUNDU)


def alerts_of(session: Session, equipment_id: int, *statuses: AlertStatus) -> list[Alert]:
    statement = select(Alert).where(
        Alert.alert_type == AlertType.DUSUK_STOK, Alert.equipment_id == equipment_id
    )
    if statuses:
        statement = statement.where(Alert.status.in_(statuses))
    return list(session.scalars(statement.order_by(Alert.alert_id)))


def open_alerts(session: Session, equipment: Equipment | int) -> list[Alert]:
    equipment_id = equipment if isinstance(equipment, int) else equipment.equipment_id
    return alerts_of(session, equipment_id, *OPEN)


def move(client: ApiClient, equipment: Equipment, movement_type: str, quantity: int, **extra):
    response = client.post(
        MOVEMENTS,
        json={
            "equipment_id": equipment.equipment_id,
            "movement_type": movement_type,
            "quantity": quantity,
            **extra,
        },
    )
    return response


# --- FR-12 / BR-02: manual movements raise the alert --------------------------------------------


def test_at_fr_12_an_exit_to_exactly_the_minimum_raises_the_alert(
    depo_client: ApiClient, db_session
):
    # Stock 11, minimum 10, exit 1 -> stock 10 = minimum (the equality case).
    ball = make_equipment(db_session, name="Futbol Topu", stock_qty=11, min_stock=10)

    assert move(depo_client, ball, "CIKIS", 1).status_code == 201

    [alert] = open_alerts(db_session, ball)
    assert alert.status == AlertStatus.ACIK
    assert alert.message == "Futbol Topu stok seviyesi kritik (10/10)."


def test_an_exit_below_the_minimum_raises_the_alert(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session, stock_qty=20, min_stock=10)

    move(depo_client, ball, "CIKIS", 15)

    assert len(open_alerts(db_session, ball)) == 1


def test_zero_stock_with_minimum_zero_raises_the_alert(depo_client: ApiClient, db_session):
    # D-25: FR-12 exactly as written, so 0 <= 0 is low stock.
    cones = make_equipment(db_session, stock_qty=2, min_stock=0)

    move(depo_client, cones, "CIKIS", 2)

    assert len(open_alerts(db_session, cones)) == 1


def test_a_downward_correction_raises_the_alert(depo_client: ApiClient, db_session):
    vests = make_equipment(db_session, stock_qty=6, min_stock=5)

    move(depo_client, vests, "DUZELTME", 2, direction="EKSI", note="Sayım farkı")

    assert len(open_alerts(db_session, vests)) == 1


def test_an_exit_that_stays_above_the_minimum_raises_nothing(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session, stock_qty=20, min_stock=10)

    move(depo_client, ball, "CIKIS", 9)  # 11 > 10

    assert alerts_of(db_session, ball.equipment_id) == []


def test_a_refused_exit_raises_nothing(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session, stock_qty=11, min_stock=10)

    response = move(depo_client, ball, "CIKIS", 12)  # BR-01

    assert response.status_code == 409
    assert alerts_of(db_session, ball.equipment_id) == []


# --- FR-14: back above the minimum resolves it --------------------------------------------------


def test_at_fr_14_an_entry_above_the_minimum_resolves_the_alert(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session, stock_qty=11, min_stock=10)
    move(depo_client, ball, "CIKIS", 2)  # 9 -> alert
    assert len(open_alerts(db_session, ball)) == 1

    move(depo_client, ball, "GIRIS", 5)  # 14 > 10

    assert open_alerts(db_session, ball) == []
    [resolved] = alerts_of(db_session, ball.equipment_id)
    assert resolved.status == AlertStatus.COZULDU


def test_an_entry_that_stays_at_the_minimum_keeps_the_alert(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session, stock_qty=11, min_stock=10)
    move(depo_client, ball, "CIKIS", 3)  # 11 -> 8: becomes low -> alert

    move(depo_client, ball, "GIRIS", 2)  # 10 = minimum: still low

    assert len(open_alerts(db_session, ball)) == 1


def test_an_upward_correction_above_the_minimum_resolves_it(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session, stock_qty=11, min_stock=10)
    move(depo_client, ball, "CIKIS", 2)  # 11 -> 9: alert
    assert len(open_alerts(db_session, ball)) == 1

    move(depo_client, ball, "DUZELTME", 5, direction="ARTI", note="Sayım farkı")

    assert open_alerts(db_session, ball) == []


def test_a_read_alert_is_also_resolved(depo_client: ApiClient, db_session):
    # OKUNDU (read) is still open (database-schema §2.12); it is resolved like ACIK.
    ball = make_equipment(db_session, stock_qty=5, min_stock=10)
    make_alert(db_session, equipment_id=ball.equipment_id, status=AlertStatus.OKUNDU)

    move(depo_client, ball, "GIRIS", 10)

    assert open_alerts(db_session, ball) == []


# --- FR-14: editing the minimum -----------------------------------------------------------------


def test_raising_the_minimum_above_the_stock_raises_the_alert(depo_client: ApiClient, db_session):
    ball = make_equipment(db_session, name="Basketbol Topu", stock_qty=8, min_stock=5)

    response = depo_client.patch(f"{EQUIPMENT}/{ball.equipment_id}", json={"min_stock": 8})

    assert response.status_code == 200
    assert response.json()["has_open_low_stock_alert"] is True
    [alert] = open_alerts(db_session, ball)
    assert alert.message == "Basketbol Topu stok seviyesi kritik (8/8)."


def test_lowering_the_minimum_below_the_stock_resolves_the_alert(
    depo_client: ApiClient, db_session
):
    ball = make_equipment(db_session, stock_qty=8, min_stock=5)
    depo_client.patch(f"{EQUIPMENT}/{ball.equipment_id}", json={"min_stock": 9})  # becomes low
    assert len(open_alerts(db_session, ball)) == 1

    response = depo_client.patch(f"{EQUIPMENT}/{ball.equipment_id}", json={"min_stock": 7})

    assert response.json()["has_open_low_stock_alert"] is False
    assert open_alerts(db_session, ball) == []


def test_an_edit_without_a_minimum_change_does_not_check(depo_client: ApiClient, db_session):
    # A rename is not a stock change: a product already low but without an alert (inserted
    # directly) gets none from it.
    ball = make_equipment(db_session, stock_qty=1, min_stock=5)

    depo_client.patch(f"{EQUIPMENT}/{ball.equipment_id}", json={"name": "Yeni Ad"})

    assert alerts_of(db_session, ball.equipment_id) == []


# --- Product creation (agreed with Lina; BR-02 state rule) --------------------------------------


@pytest.mark.parametrize(
    ("initial_qty", "min_stock", "alerted"),
    [(None, 5, True), (0, 0, True), (3, 3, True), (6, 5, False)],
    ids=["no-stock-min-5", "zero-of-zero", "at-the-minimum", "above-the-minimum"],
)
def test_a_new_counted_product_at_or_below_its_minimum_gets_the_alert(
    depo_client: ApiClient, db_session, initial_qty, min_stock, alerted
):
    category = make_category(db_session)
    body = {
        "name": "Yeni Ürün",
        "category_id": category.category_id,
        "track_type": "SAYIMLI",
        "unit": "adet",
        "min_stock": min_stock,
    }
    if initial_qty is not None:
        body["initial_qty"] = initial_qty

    response = depo_client.post(EQUIPMENT, json=body)

    assert response.status_code == 201
    assert response.json()["has_open_low_stock_alert"] is alerted
    assert len(open_alerts(db_session, response.json()["equipment_id"])) == int(alerted)


# --- FR-15 / BR-03: never two open alerts -------------------------------------------------------


def test_at_fr_15_two_exits_under_the_minimum_keep_one_open_alert(
    depo_client: ApiClient, db_session
):
    ball = make_equipment(db_session, stock_qty=11, min_stock=10)

    move(depo_client, ball, "CIKIS", 2)
    move(depo_client, ball, "CIKIS", 3)
    depo_client.patch(f"{EQUIPMENT}/{ball.equipment_id}", json={"min_stock": 12})

    assert len(open_alerts(db_session, ball)) == 1


def test_a_product_already_low_gets_no_second_alert_on_later_changes(
    depo_client: ApiClient, db_session
):
    # Option A: only the change that crosses the minimum raises; every later change that keeps
    # the product low (exit, entry, correction, higher minimum) adds nothing.
    ball = make_equipment(db_session, stock_qty=12, min_stock=10)
    move(depo_client, ball, "CIKIS", 2)  # 12 -> 10: becomes low -> the alert
    first = open_alerts(db_session, ball)

    move(depo_client, ball, "CIKIS", 3)  # 7
    move(depo_client, ball, "GIRIS", 1)  # 8, still low
    move(depo_client, ball, "DUZELTME", 1, direction="EKSI", note="Sayım")  # 7
    depo_client.patch(f"{EQUIPMENT}/{ball.equipment_id}", json={"min_stock": 15})

    assert [a.alert_id for a in open_alerts(db_session, ball)] == [a.alert_id for a in first]
    assert len(alerts_of(db_session, ball.equipment_id)) == 1


def test_trade_off_a_product_low_before_l5_without_alert_gets_it_at_its_next_drop(
    depo_client: ApiClient, db_session
):
    # Documented trade-off of option A: a product that was already low *without* an alert (data
    # from before [L5], inserted here directly) gets no alert from a change that keeps it low,
    # but it does as soon as it goes above the minimum and drops again.
    ball = make_equipment(db_session, stock_qty=5, min_stock=10)

    move(depo_client, ball, "CIKIS", 1)  # 4: stays low, no transition
    assert alerts_of(db_session, ball.equipment_id) == []

    move(depo_client, ball, "GIRIS", 10)  # 14: above
    move(depo_client, ball, "CIKIS", 5)  # 9: becomes low

    assert len(open_alerts(db_session, ball)) == 1


def test_a_new_alert_after_a_resolved_one(depo_client: ApiClient, db_session):
    # Only *open* alerts block a new one: after COZULDU the next drop raises a fresh alert.
    ball = make_equipment(db_session, stock_qty=11, min_stock=10)
    move(depo_client, ball, "CIKIS", 2)
    move(depo_client, ball, "GIRIS", 5)

    move(depo_client, ball, "CIKIS", 5)

    statuses = [alert.status for alert in alerts_of(db_session, ball.equipment_id)]
    assert statuses == [AlertStatus.COZULDU, AlertStatus.ACIK]


# --- D-25: serial units never ------------------------------------------------------------------


def test_a_serial_unit_never_raises_low_stock(depo_client: ApiClient, db_session):
    category = make_category(db_session)
    created = depo_client.post(
        EQUIPMENT,
        json={
            "name": "Kale Filesi",
            "category_id": category.category_id,
            "track_type": "SERINO",
            "serial_no": "KF-L5-001",
            "unit": "adet",
            "min_stock": 0,
        },
    ).json()
    unit = db_session.get(Equipment, created["equipment_id"])

    move(depo_client, unit, "GIRIS", 1)
    move(depo_client, unit, "CIKIS", 1)
    depo_client.patch(f"{EQUIPMENT}/{unit.equipment_id}", json={"min_stock": 1})

    assert created["has_open_low_stock_alert"] is False
    assert alerts_of(db_session, unit.equipment_id) == []


# --- Badge and filter data, FR-13 data ----------------------------------------------------------


def test_the_list_flags_the_alert_and_the_dusuk_filter_finds_the_product(
    depo_client: ApiClient, db_session
):
    category = make_category(db_session)
    low = make_equipment(db_session, category, name="Az Kalan L5", stock_qty=4, min_stock=3)
    make_equipment(db_session, category, name="Bol L5", stock_qty=50, min_stock=3)
    move(depo_client, low, "CIKIS", 1)  # 3 = minimum

    items = depo_client.get(
        EQUIPMENT, params={"category_id": category.category_id, "stock_state": "DUSUK"}
    ).json()["items"]

    assert [(i["name"], i["stock_state"], i["has_open_low_stock_alert"]) for i in items] == [
        ("Az Kalan L5", "DUSUK", True)
    ]


@pytest.mark.parametrize(
    ("role", "sees"),
    [(RoleName.DEPO_SORUMLUSU, True), (RoleName.YONETICI, True), (RoleName.TEKNIK_PERSONEL, False)],
)
def test_at_fr_13_the_alert_reaches_depo_and_yonetici_only(
    client_as, depo_client: ApiClient, db_session, role, sees
):
    # FR-13: the inventory module produces the data; Kusai's dashboard shows it per role (D-19).
    ball = make_equipment(db_session, name="Uyarı Topu L5", stock_qty=11, min_stock=10)
    move(depo_client, ball, "CIKIS", 1)

    recent = client_as(role).get("/api/v1/dashboard/summary").json()["recent_alerts"]

    assert (
        any(
            alert["alert_type"] == "DUSUK_STOK" and "Uyarı Topu L5" in alert["message"]
            for alert in recent
        )
        is sees
    )


# --- BR-03: two withdrawals at the same moment -> one alert -------------------------------------
#
# Needs real commits on two connections, so it uses its own rows and removes them afterwards.


@pytest.fixture
def committed(migrated_engine: Engine) -> Iterator[SimpleNamespace]:
    """Committed rows on the test database: one user, two counted products at 11 / minimum 10
    (`equipment_id` and `other_id`), removed again after the test."""
    make_session = sessionmaker(bind=migrated_engine, expire_on_commit=False)
    with make_session() as session:
        user = make_user(session, RoleName.DEPO_SORUMLUSU)
        category = make_category(session)
        equipment = make_equipment(session, category, stock_qty=11, min_stock=10)
        other = make_equipment(session, category, stock_qty=11, min_stock=10)
        session.commit()
        rows = SimpleNamespace(
            make_session=make_session,
            user_id=user.user_id,
            category_id=category.category_id,
            equipment_id=equipment.equipment_id,
            other_id=other.equipment_id,
        )
    yield rows
    with migrated_engine.begin() as connection:
        ids = {
            "u": rows.user_id,
            "c": rows.category_id,
            "e": rows.equipment_id,
            "o": rows.other_id,
        }
        for statement in (
            "DELETE FROM audit_logs WHERE user_id = :u",
            "DELETE FROM alerts WHERE equipment_id IN (:e, :o)",
            "DELETE FROM stock_movements WHERE equipment_id IN (:e, :o)",
            "DELETE FROM equipment WHERE equipment_id IN (:e, :o)",
            "DELETE FROM categories WHERE category_id = :c",
            "DELETE FROM users WHERE user_id = :u",
        ):
            connection.execute(text(statement), ids)


def withdraw_one(rows: SimpleNamespace, equipment_id: int, start: threading.Barrier) -> None:
    """One exit of 1 on its own session and transaction (the service commits)."""
    with rows.make_session() as session:
        actor = session.get(User, rows.user_id)
        start.wait(timeout=10)
        service.create_stock_movement(
            session,
            actor,
            StockMovementCreate(
                equipment_id=equipment_id, movement_type=MovementType.CIKIS, quantity=1
            ),
        )


def committed_state(rows: SimpleNamespace, equipment_id: int) -> tuple[int, int, int]:
    """(stock_qty, movement rows, open DUSUK_STOK alerts) as committed."""
    with rows.make_session() as check:
        stock = check.scalar(
            select(Equipment.stock_qty).where(Equipment.equipment_id == equipment_id)
        )
        movements = check.scalar(
            select(func.count()).where(StockMovement.equipment_id == equipment_id)
        )
        open_count = check.scalar(
            select(func.count()).where(
                Alert.alert_type == AlertType.DUSUK_STOK,
                Alert.equipment_id == equipment_id,
                Alert.status.in_(OPEN),
            )
        )
    return stock, movements, open_count


def test_two_different_products_going_low_together_both_succeed(
    committed: SimpleNamespace, monkeypatch
):
    """Regression test for the deadlock found in review: two DIFFERENT products cross into low
    stock at the same moment, on two real transactions. Both requests are held right before
    they insert their alert, so they overlap exactly where a locking read on `alerts` (gap lock
    on the same index gap) made MySQL abort one of them (error 1213). Now both succeed, both
    movements are stored and each product has its own alert."""
    rows = committed
    start = threading.Barrier(2)
    before_insert = threading.Barrier(2, timeout=5)
    raise_alert = service.alerts.raise_alert

    def raise_when_both_are_ready(*args, **kwargs):
        before_insert.wait()  # both transactions hold their row lock and are about to insert
        return raise_alert(*args, **kwargs)

    monkeypatch.setattr(service.alerts, "raise_alert", raise_when_both_are_ready)
    failures: list[BaseException] = []

    def run(equipment_id: int) -> None:
        try:
            withdraw_one(rows, equipment_id, start)
        except BaseException as error:  # noqa: BLE001 - reported to the test thread below
            failures.append(error)

    threads = [
        threading.Thread(target=run, args=(equipment_id,))
        for equipment_id in (rows.equipment_id, rows.other_id)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)

    assert failures == []
    assert committed_state(rows, rows.equipment_id) == (10, 1, 1)
    assert committed_state(rows, rows.other_id) == (10, 1, 1)


def test_at_br_03_two_parallel_exits_under_the_minimum_leave_one_open_alert(
    committed: SimpleNamespace, monkeypatch
):
    """Stock 11, minimum 10, two exits of 1 at the same moment on two real transactions: both
    succeed (11 -> 10 -> 9), but only one DUSUK_STOK alert is open afterwards.

    Each caller pauses after its stock check and before writing. With the row lock the second
    caller is still waiting for the lock, so the pause times out and the calls run one after the
    other; the second one reads stock 10 under the lock - already low - so it does not raise
    (option A). A plain read of `alerts` would not do: under REPEATABLE READ it saw the second
    transaction's older snapshot without the first alert, and two alerts were opened."""
    rows = committed
    start = threading.Barrier(2)
    between = threading.Barrier(2, timeout=3)
    record_movement = service._record_movement

    def record_after_both_checked(*args, **kwargs):
        # A broken barrier means the other caller is waiting for the row lock: expected.
        with contextlib.suppress(threading.BrokenBarrierError):
            between.wait()
        return record_movement(*args, **kwargs)

    monkeypatch.setattr(service, "_record_movement", record_after_both_checked)
    results: list[str] = []
    failures: list[BaseException] = []

    def withdraw() -> None:
        try:
            with rows.make_session() as session:
                actor = session.get(User, rows.user_id)
                start.wait(timeout=10)
                service.create_stock_movement(
                    session,
                    actor,
                    StockMovementCreate(
                        equipment_id=rows.equipment_id,
                        movement_type=MovementType.CIKIS,
                        quantity=1,
                    ),
                )
                results.append("ok")
        except BaseException as error:  # noqa: BLE001 - reported to the test thread below
            failures.append(error)

    threads = [threading.Thread(target=withdraw) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)

    assert failures == []
    assert results == ["ok", "ok"]
    # stock 9, both movements stored, exactly one open alert
    assert committed_state(rows, rows.equipment_id) == (9, 2, 1)
