"""Shared test infrastructure works as documented: factories and per-role clients (M1-KUS-05)."""

from collections.abc import Callable

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import AlertType, RoleName
from app.models import Assignment, FaultReport
from app.modules.assignments.models import ReturnCondition
from app.modules.inventory.models import MovementDirection, MovementType, TrackType
from tests.clients import ApiClient
from tests.factories import (
    FACTORIES,
    get_role,
    make_alert,
    make_assignment_return,
    make_equipment,
    make_fault_report,
    make_maintenance_record,
    make_stock_movement,
    make_user,
)

ME = "/api/v1/auth/me"


# --- Factories ----------------------------------------------------------------------------------


def test_every_table_has_a_factory():
    assert set(FACTORIES) == set(Base.metadata.tables)


@pytest.mark.parametrize(
    "table", sorted(name for name, factory in FACTORIES.items() if factory is not None)
)
def test_each_factory_inserts_a_valid_row(db_session: Session, table: str):
    row = FACTORIES[table](db_session)
    db_session.flush()

    primary_key = Base.metadata.tables[table].primary_key.columns[0].name
    assert getattr(row, primary_key) is not None
    assert db_session.scalar(select(func.count()).select_from(Base.metadata.tables[table])) >= 1


def test_factories_can_be_called_repeatedly(db_session: Session):
    # Unique columns (e-mail, names, serial numbers) must not collide.
    for _ in range(3):
        for table, factory in FACTORIES.items():
            if factory is not None and table != "alerts":
                factory(db_session)


def test_overrides_and_shared_parents(db_session: Session):
    ball = make_equipment(db_session, name="Futbol Topu", stock_qty=8, min_stock=10)
    movement = make_stock_movement(db_session, equipment=ball, quantity=3)

    assert (ball.name, ball.stock_qty, ball.min_stock) == ("Futbol Topu", 8, 10)
    assert movement.equipment_id == ball.equipment_id


def test_constraint_dependent_defaults(db_session: Session):
    serial = make_equipment(db_session, serial=True)
    correction = make_stock_movement(db_session, movement_type=MovementType.DUZELTME)
    damaged = make_assignment_return(db_session, return_condition=ReturnCondition.HASARLI)
    repair = make_maintenance_record(
        db_session, facility_id=None, equipment_id=make_equipment(db_session).equipment_id
    )
    facility_fault = make_fault_report(
        db_session, facility_id=make_maintenance_record(db_session).facility_id
    )

    assert (serial.track_type, serial.stock_qty, serial.serial_no is not None) == (
        TrackType.SERINO,
        1,
        True,
    )
    assert correction.direction == MovementDirection.ARTI
    fault = db_session.get(FaultReport, damaged.fault_id)
    assert fault.equipment_id == db_session.get(Assignment, damaged.assignment_id).equipment_id
    assert (repair.facility_id, repair.equipment_id is not None) == (None, True)
    assert (facility_fault.equipment_id, facility_fault.affected_qty) == (None, None)


@pytest.mark.parametrize(
    ("alert_type", "target"),
    [
        (AlertType.DUSUK_STOK, "equipment_id"),
        (AlertType.IADE_GECIKTI, "assignment_id"),
        (AlertType.BAKIM_YAKLASIYOR, "plan_id"),
        (AlertType.BAKIM_GECIKTI, "plan_id"),
    ],
)
def test_alert_gets_the_target_its_type_needs(
    db_session: Session, alert_type: AlertType, target: str
):
    alert = make_alert(db_session, alert_type)

    assert getattr(alert, target) is not None


def test_make_user_accepts_the_test_password_at_login(client: ApiClient, db_session: Session):
    user = make_user(db_session, RoleName.TEKNIK_PERSONEL)

    response = client.post(
        "/api/v1/auth/login", json={"email": user.email, "password": "Test-Parola-2026"}
    )

    assert response.status_code == 200


# --- Clients --------------------------------------------------------------------------------------


def test_anonymous_client_has_no_session(client: ApiClient):
    assert client.user is None
    assert client.get(ME).status_code == 401


@pytest.mark.parametrize(
    ("fixture", "role"),
    [
        ("yonetici_client", "YONETICI"),
        ("depo_client", "DEPO_SORUMLUSU"),
        ("teknik_client", "TEKNIK_PERSONEL"),
    ],
)
def test_role_clients_are_logged_in(request: pytest.FixtureRequest, fixture: str, role: str):
    api: ApiClient = request.getfixturevalue(fixture)

    response = api.get(ME)

    assert response.status_code == 200
    assert response.json()["role"]["role_name"] == role
    assert response.json()["user_id"] == api.user.user_id


def test_role_client_runs_once_per_role(role_client: ApiClient):
    assert role_client.get(ME).json()["role"]["role_name"] == role_client.user.role.role_name


def test_clients_in_one_test_are_independent(
    yonetici_client: ApiClient, depo_client: ApiClient, client: ApiClient
):
    ids = {yonetici_client.get(ME).json()["user_id"], depo_client.get(ME).json()["user_id"]}

    assert len(ids) == 2
    assert client.get(ME).status_code == 401


def test_client_as_logs_in_an_existing_or_new_user(
    client_as: Callable[..., ApiClient], db_session: Session
):
    existing = make_user(db_session, RoleName.DEPO_SORUMLUSU, full_name="Ahmet Demir")

    as_existing = client_as(user=existing)
    as_new = client_as(RoleName.TEKNIK_PERSONEL, full_name="Zeynep Arslan")

    assert as_existing.get(ME).json()["full_name"] == "Ahmet Demir"
    assert as_new.get(ME).json()["full_name"] == "Zeynep Arslan"


def test_api_sees_rows_created_with_factories(depo_client: ApiClient, db_session: Session):
    # The API uses the test's own session: factory rows are visible, and rolled back afterwards.
    assert depo_client.user.role_id == get_role(db_session, RoleName.DEPO_SORUMLUSU).role_id
    assert depo_client.get(ME).json()["email"] == depo_client.user.email
