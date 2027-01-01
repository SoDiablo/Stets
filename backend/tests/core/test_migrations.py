"""Migration history tests (M1-KUS-02): upgrade/downgrade and model ↔ database consistency."""

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Connection, Engine, inspect, text

import app.models  # noqa: F401  (registers every table)
from app.core.database import Base
from tests.conftest import alembic_config

EXPECTED_TABLES = {
    "roles",
    "users",
    "persons",
    "facilities",
    "categories",
    "equipment",
    "stock_movements",
    "assignments",
    "maintenance_plans",
    "maintenance_records",
    "fault_reports",
    "alerts",
    "audit_logs",
    "assignment_returns",
    "facility_status_history",
    "password_reset_tokens",
    "assignment_exceptions",
    "scrap_requests",
    # Proje 3 (0004, P3-F0)
    "facility_closures",
    "reservations",
    "reservation_equipment_requests",
    "area_equipment_limits",
    "subscriptions",
    "credit_movements",
    "access_points",
    "access_passes",
    "access_logs",
    "notifications",
}
EXPECTED_ROLES = {"YONETICI", "DEPO_SORUMLUSU", "TEKNIK_PERSONEL", "UYE"}
HEAD = "0005"


def table_names(connection: Connection) -> set[str]:
    rows = connection.execute(
        text("SELECT TABLE_NAME FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE()")
    )
    return set(rows.scalars())


def test_models_define_exactly_the_schema_tables():
    assert set(Base.metadata.tables) == EXPECTED_TABLES


def test_upgrade_creates_all_tables_and_roles(migrated_engine: Engine):
    with migrated_engine.connect() as connection:
        assert table_names(connection) == EXPECTED_TABLES | {"alembic_version"}
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        roles = set(connection.execute(text("SELECT role_name FROM roles")).scalars())

        assert version == HEAD
    assert roles == EXPECTED_ROLES


def test_downgrade_to_base_and_upgrade_again(migrated_engine: Engine):
    with migrated_engine.begin() as connection:
        command.downgrade(alembic_config(connection), "base")
    with migrated_engine.connect() as connection:
        tables_after_downgrade = table_names(connection)
        versions_after_downgrade = connection.execute(
            text("SELECT COUNT(*) FROM alembic_version")
        ).scalar_one()

    with migrated_engine.begin() as connection:
        command.upgrade(alembic_config(connection), "head")
    with migrated_engine.connect() as connection:
        tables_after_upgrade = table_names(connection)
        roles = set(connection.execute(text("SELECT role_name FROM roles")).scalars())

    assert tables_after_downgrade == {"alembic_version"}
    assert versions_after_downgrade == 0
    assert tables_after_upgrade == EXPECTED_TABLES | {"alembic_version"}
    assert roles == EXPECTED_ROLES


def test_0004_down_and_up_keeps_proje2_data_and_maps_area_types(migrated_engine: Engine):
    """P3-F0: 0003 data survives 0004 down/up; old facility_type text becomes area_type."""
    with migrated_engine.begin() as connection:
        command.downgrade(alembic_config(connection), "0003")
        for name, kind in [("M1", "Futbol Sahası"), ("M2", "Kapalı Salon"), ("M3", "Tenis Kortu")]:
            connection.execute(
                text("INSERT INTO facilities (name, facility_type) VALUES (:n, :k)"),
                {"n": name, "k": kind},
            )
        command.upgrade(alembic_config(connection), "head")
    with migrated_engine.connect() as connection:
        area_types = dict(
            connection.execute(
                text("SELECT name, area_type FROM facilities WHERE name LIKE 'M_'")
            ).all()
        )
        roles = set(connection.execute(text("SELECT role_name FROM roles")).scalars())
    # The database is shared by the whole session; DDL cannot be rolled back, so clean up.
    with migrated_engine.begin() as connection:
        connection.execute(text("DELETE FROM facilities WHERE name IN ('M1', 'M2', 'M3')"))

    assert area_types == {"M1": "HALI_SAHA", "M2": "BASKETBOL", "M3": "TENIS"}
    assert roles == EXPECTED_ROLES


def test_0004_downgrade_refuses_to_run_while_members_exist(migrated_engine: Engine):
    """The check comes before any DDL, so a refused downgrade leaves the schema whole."""
    with migrated_engine.begin() as connection:
        connection.execute(
            text("INSERT INTO persons (full_name, person_type) VALUES ('Üye M4', 'UYE')")
        )
        # Later migrations first (their DDL cannot be rolled back with the refused step).
        command.downgrade(alembic_config(connection), "0004")
    try:
        with (
            pytest.raises(RuntimeError, match="member accounts or persons exist"),
            migrated_engine.begin() as connection,
        ):
            command.downgrade(alembic_config(connection), "0003")
        assert set(inspect(migrated_engine).get_table_names()) >= EXPECTED_TABLES
    finally:
        with migrated_engine.begin() as connection:
            connection.execute(text("DELETE FROM persons WHERE full_name = 'Üye M4'"))
            command.upgrade(alembic_config(connection), "head")


OLD_MAINTENANCE_TYPES = ("BICME", "HAVALANDIRMA", "GUBRELEME", "SULAMA", "CIM_EKIMI", "ILACLAMA")
NEW_MAINTENANCE_TYPES = (
    "ZEMIN_TEMIZLIGI",
    "CIZGI_ZEMIN_BOYAMA",
    "FILE_KONTROLU",
    "POTA_KONTROLU",
    "SU_ANALIZI",
    "FILTRE_TEMIZLIGI",
    "HIJYEN_DEZENFEKSIYON",
    "CIHAZ_BAKIMI",
    "TESISAT_KONTROLU",
)
ADD_PLAN = text(
    "INSERT INTO maintenance_plans (facility_id, maintenance_type, period_days, next_date) "
    "SELECT facility_id, :kind, 30, '2027-02-01' FROM facilities WHERE name = 'M5'"
)
PLAN_TYPES = text(
    "SELECT maintenance_type FROM maintenance_plans JOIN facilities USING (facility_id) "
    "WHERE name = 'M5' ORDER BY plan_id"
)


def _remove_m5(engine: Engine) -> None:
    with engine.begin() as connection:
        connection.execute(
            text(
                "DELETE FROM maintenance_plans WHERE facility_id IN "
                "(SELECT facility_id FROM facilities WHERE name = 'M5')"
            )
        )
        connection.execute(text("DELETE FROM facilities WHERE name = 'M5'"))


def test_0005_down_and_up_keeps_existing_plans_and_stores_every_new_type(
    migrated_engine: Engine,
):
    """P3-Hi2 (#131): the six old values and their plans survive; all nine new values fit."""
    try:
        with migrated_engine.begin() as connection:
            connection.execute(
                text("INSERT INTO facilities (name, facility_type) VALUES ('M5', 'Saha')")
            )
            for kind in OLD_MAINTENANCE_TYPES:
                connection.execute(ADD_PLAN, {"kind": kind})
            command.downgrade(alembic_config(connection), "0004")
        with migrated_engine.connect() as connection:
            after_downgrade = list(connection.execute(PLAN_TYPES).scalars())
        with migrated_engine.begin() as connection:
            command.upgrade(alembic_config(connection), "head")
            for kind in NEW_MAINTENANCE_TYPES:
                connection.execute(ADD_PLAN, {"kind": kind})
        with migrated_engine.connect() as connection:
            after_upgrade = list(connection.execute(PLAN_TYPES).scalars())
    finally:
        _remove_m5(migrated_engine)

    assert after_downgrade == list(OLD_MAINTENANCE_TYPES)
    assert after_upgrade == [*OLD_MAINTENANCE_TYPES, *NEW_MAINTENANCE_TYPES]


def test_0005_downgrade_refuses_while_a_plan_uses_a_new_type(migrated_engine: Engine):
    """Checked before any DDL: the plan and its value stay, the version stays 0005."""
    try:
        with migrated_engine.begin() as connection:
            connection.execute(
                text("INSERT INTO facilities (name, facility_type) VALUES ('M5', 'Havuz')")
            )
            connection.execute(ADD_PLAN, {"kind": "SU_ANALIZI"})
        with (
            pytest.raises(RuntimeError, match="use the new maintenance types"),
            migrated_engine.begin() as connection,
        ):
            command.downgrade(alembic_config(connection), "0004")
        with migrated_engine.connect() as connection:
            kept = list(connection.execute(PLAN_TYPES).scalars())
            version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
    finally:
        _remove_m5(migrated_engine)

    assert kept == ["SU_ANALIZI"]
    assert version == HEAD


def test_models_match_migrated_database(migrated_engine: Engine):
    """Fails when a model and the migration history drift apart (missing migration)."""
    with migrated_engine.connect() as connection:
        context = MigrationContext.configure(connection, opts={"compare_type": True})
        differences = compare_metadata(context, Base.metadata)

    assert differences == []
