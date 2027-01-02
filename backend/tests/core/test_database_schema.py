"""Database schema tests (M1-KUS-02) against the migrated MySQL test database.

Covers the Turkish connection settings, table options, RESTRICT foreign keys, indexes and the
database-level guards for the business rules (BR-01, BR-02, BR-05, BR-06, BR-07, BR-11, BR-13 …).
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import pytest
from sqlalchemy import CheckConstraint, Connection, text
from sqlalchemy.exc import DBAPIError

import app.models  # noqa: F401  (registers every table)
from app.core.database import Base

CHECK_VIOLATED = 3819
DUPLICATE_KEY = 1062
ROW_IS_REFERENCED = 1451
NO_REFERENCED_ROW = 1452
DATA_TRUNCATED = 1265  # invalid ENUM value in strict mode


def mysql_error(connection: Connection, statement: str, params: dict[str, Any]) -> int | None:
    """Run one statement in a savepoint; return the MySQL error code, or None if it succeeded."""
    try:
        with connection.begin_nested():
            connection.execute(text(statement), params)
    except DBAPIError as error:
        return error.orig.args[0]
    return None


def insert(connection: Connection, statement: str, **params: Any) -> int:
    return connection.execute(text(statement), params).lastrowid


@pytest.fixture
def rows(db_connection: Connection) -> dict[str, int]:
    """One valid row in every table that the constraint cases refer to."""
    c = db_connection
    ids: dict[str, int] = {}
    ids["role"] = c.execute(
        text("SELECT role_id FROM roles WHERE role_name = 'YONETICI'")
    ).scalar_one()
    ids["user"] = insert(
        c,
        "INSERT INTO users (role_id, full_name, email, password_hash)"
        " VALUES (:role, 'Ayşe Yılmaz', 'ayse@stets.local', 'x')",
        role=ids["role"],
    )
    ids["category"] = insert(c, "INSERT INTO categories (category_name) VALUES ('Top')")
    ids["counted"] = insert(
        c,
        "INSERT INTO equipment (category_id, name, track_type, unit, stock_qty, min_stock)"
        " VALUES (:category, 'Futbol Topu', 'SAYIMLI', 'adet', 10, 2)",
        category=ids["category"],
    )
    ids["serial"] = insert(
        c,
        "INSERT INTO equipment (category_id, name, track_type, serial_no, unit, stock_qty,"
        " min_stock) VALUES (:category, 'Saha Robotu', 'SERINO', 'SN-001', 'adet', 1, 0)",
        category=ids["category"],
    )
    ids["person"] = insert(
        c,
        "INSERT INTO persons (full_name, person_type) VALUES ('Ahmet Demir', 'SPORCU')",
    )
    ids["facility"] = insert(
        c,
        "INSERT INTO facilities (name, facility_type, capacity)"
        " VALUES ('Saha 1', 'Futbol Sahası', 22)",
    )
    ids["assignment"] = insert(
        c,
        "INSERT INTO assignments (equipment_id, person_id, issued_by, quantity, issue_date,"
        " due_date) VALUES (:eq, :person, :user, 5, '2026-11-03', '2026-12-03')",
        eq=ids["counted"],
        person=ids["person"],
        user=ids["user"],
    )
    ids["fault"] = insert(
        c,
        "INSERT INTO fault_reports (equipment_id, reported_by, description, severity, affected_qty)"
        " VALUES (:eq, :user, 'Patlak', 'ORTA', 1)",
        eq=ids["counted"],
        user=ids["user"],
    )
    ids["reservation"] = insert(
        c,
        "INSERT INTO reservations (facility_id, member_user_id, created_by, starts_at, ends_at)"
        " VALUES (:f, :u, :u, '2027-01-05 18:00:00', '2027-01-05 19:00:00')",
        f=ids["facility"],
        u=ids["user"],
    )
    return ids


@dataclass(frozen=True)
class Case:
    statement: str
    params: Callable[[dict[str, int]], dict[str, Any]]
    expected: int | None  # MySQL error code, or None when the row must be accepted


CASES: dict[str, Case] = {
    # --- equipment (BR-01, BR-02, BR-05, D-12) ---
    "BR-01 stock below zero": Case(
        "UPDATE equipment SET stock_qty = -1 WHERE equipment_id = :id",
        lambda r: {"id": r["counted"]},
        CHECK_VIOLATED,
    ),
    "BR-02 negative minimum stock": Case(
        "UPDATE equipment SET min_stock = -1 WHERE equipment_id = :id",
        lambda r: {"id": r["counted"]},
        CHECK_VIOLATED,
    ),
    "faulty quantity below zero": Case(
        "UPDATE equipment SET faulty_qty = -1 WHERE equipment_id = :id",
        lambda r: {"id": r["counted"]},
        CHECK_VIOLATED,
    ),
    "D-12 serial unit without serial number": Case(
        "INSERT INTO equipment (category_id, name, track_type, unit, min_stock)"
        " VALUES (:cat, 'Robot', 'SERINO', 'adet', 0)",
        lambda r: {"cat": r["category"]},
        CHECK_VIOLATED,
    ),
    "D-12 serial unit with stock 2": Case(
        "UPDATE equipment SET stock_qty = 2 WHERE equipment_id = :id",
        lambda r: {"id": r["serial"]},
        CHECK_VIOLATED,
    ),
    "D-12 counted equipment with serial number": Case(
        "INSERT INTO equipment (category_id, name, track_type, serial_no, unit, min_stock)"
        " VALUES (:cat, 'Top', 'SAYIMLI', 'SN-999', 'adet', 0)",
        lambda r: {"cat": r["category"]},
        CHECK_VIOLATED,
    ),
    "BR-05 duplicate serial number": Case(
        "INSERT INTO equipment (category_id, name, track_type, serial_no, unit, min_stock)"
        " VALUES (:cat, 'Robot 2', 'SERINO', 'SN-001', 'adet', 0)",
        lambda r: {"cat": r["category"]},
        DUPLICATE_KEY,
    ),
    "unknown category": Case(
        "INSERT INTO equipment (category_id, name, track_type, unit, min_stock)"
        " VALUES (999999, 'Top', 'SAYIMLI', 'adet', 0)",
        lambda r: {},
        NO_REFERENCED_ROW,
    ),
    "valid: serial unit with stock 1 and faulty 0": Case(
        "INSERT INTO equipment (category_id, name, track_type, serial_no, unit, stock_qty,"
        " min_stock) VALUES (:cat, 'Robot 3', 'SERINO', 'SN-002', 'adet', 1, 0)",
        lambda r: {"cat": r["category"]},
        None,
    ),
    # --- categories (unique, Turkish case-insensitive) ---
    "duplicate category in other case": Case(
        "INSERT INTO categories (category_name) VALUES ('TOP')", lambda r: {}, DUPLICATE_KEY
    ),
    # --- stock movements (D-04) ---
    "movement quantity zero": Case(
        "INSERT INTO stock_movements (equipment_id, user_id, movement_type, quantity)"
        " VALUES (:eq, :user, 'GIRIS', 0)",
        lambda r: {"eq": r["counted"], "user": r["user"]},
        CHECK_VIOLATED,
    ),
    "correction without direction": Case(
        "INSERT INTO stock_movements (equipment_id, user_id, movement_type, quantity, note)"
        " VALUES (:eq, :user, 'DUZELTME', 1, 'Sayım farkı')",
        lambda r: {"eq": r["counted"], "user": r["user"]},
        CHECK_VIOLATED,
    ),
    "entry with direction": Case(
        "INSERT INTO stock_movements (equipment_id, user_id, movement_type, direction, quantity)"
        " VALUES (:eq, :user, 'GIRIS', 'ARTI', 1)",
        lambda r: {"eq": r["counted"], "user": r["user"]},
        CHECK_VIOLATED,
    ),
    "unknown movement type": Case(
        "INSERT INTO stock_movements (equipment_id, user_id, movement_type, quantity)"
        " VALUES (:eq, :user, 'TRANSFER', 1)",
        lambda r: {"eq": r["counted"], "user": r["user"]},
        DATA_TRUNCATED,
    ),
    "valid: correction with direction": Case(
        "INSERT INTO stock_movements (equipment_id, user_id, movement_type, direction, quantity,"
        " note) VALUES (:eq, :user, 'DUZELTME', 'EKSI', 1, 'Sayım farkı')",
        lambda r: {"eq": r["counted"], "user": r["user"]},
        None,
    ),
    # --- assignments (BR-06, BR-07) ---
    "assignment quantity zero": Case(
        "INSERT INTO assignments (equipment_id, person_id, issued_by, quantity, issue_date,"
        " due_date) VALUES (:eq, :p, :u, 0, '2026-11-03', '2026-12-03')",
        lambda r: {"eq": r["counted"], "p": r["person"], "u": r["user"]},
        CHECK_VIOLATED,
    ),
    "BR-06 due date before issue date": Case(
        "INSERT INTO assignments (equipment_id, person_id, issued_by, quantity, issue_date,"
        " due_date) VALUES (:eq, :p, :u, 1, '2026-11-03', '2026-11-02')",
        lambda r: {"eq": r["counted"], "p": r["person"], "u": r["user"]},
        CHECK_VIOLATED,
    ),
    "BR-07 returned more than assigned": Case(
        "UPDATE assignments SET returned_qty = 6 WHERE assignment_id = :id",
        lambda r: {"id": r["assignment"]},
        CHECK_VIOLATED,
    ),
    "valid: full return closes assignment": Case(
        "UPDATE assignments SET returned_qty = 5, status = 'KAPANDI' WHERE assignment_id = :id",
        lambda r: {"id": r["assignment"]},
        None,
    ),
    # --- assignment returns (D-03, BR-08) ---
    "damaged return without fault": Case(
        "INSERT INTO assignment_returns (assignment_id, quantity, return_condition, return_date,"
        " received_by) VALUES (:a, 1, 'HASARLI', '2026-11-10', :u)",
        lambda r: {"a": r["assignment"], "u": r["user"]},
        CHECK_VIOLATED,
    ),
    "intact return with fault": Case(
        "INSERT INTO assignment_returns (assignment_id, quantity, return_condition, return_date,"
        " received_by, fault_id) VALUES (:a, 1, 'SAGLAM', '2026-11-10', :u, :f)",
        lambda r: {"a": r["assignment"], "u": r["user"], "f": r["fault"]},
        CHECK_VIOLATED,
    ),
    "valid: damaged return with fault": Case(
        "INSERT INTO assignment_returns (assignment_id, quantity, return_condition, return_date,"
        " received_by, fault_id) VALUES (:a, 1, 'HASARLI', '2026-11-10', :u, :f)",
        lambda r: {"a": r["assignment"], "u": r["user"], "f": r["fault"]},
        None,
    ),
    "valid: lost return without fault": Case(
        "INSERT INTO assignment_returns (assignment_id, quantity, return_condition, return_date,"
        " received_by) VALUES (:a, 1, 'KAYIP', '2026-11-10', :u)",
        lambda r: {"a": r["assignment"], "u": r["user"]},
        None,
    ),
    # --- assignment exceptions (D-07) ---
    "exception used without timestamp": Case(
        "INSERT INTO assignment_exceptions (person_id, approved_by, reason, used_by_assignment_id)"
        " VALUES (:p, :u, 'Turnuva', :a)",
        lambda r: {"p": r["person"], "u": r["user"], "a": r["assignment"]},
        CHECK_VIOLATED,
    ),
    # --- facilities, maintenance (BR-11, BR-13) ---
    "facility capacity zero": Case(
        "INSERT INTO facilities (name, facility_type, capacity) VALUES ('Saha 2', 'Futbol', 0)",
        lambda r: {},
        CHECK_VIOLATED,
    ),
    "duplicate facility name": Case(
        "INSERT INTO facilities (name, facility_type) VALUES ('SAHA 1', 'Futbol')",
        lambda r: {},
        DUPLICATE_KEY,
    ),
    "BR-11 period 0 days": Case(
        "INSERT INTO maintenance_plans (facility_id, maintenance_type, period_days, next_date)"
        " VALUES (:f, 'BICME', 0, '2026-12-10')",
        lambda r: {"f": r["facility"]},
        CHECK_VIOLATED,
    ),
    "BR-11 period 366 days": Case(
        "INSERT INTO maintenance_plans (facility_id, maintenance_type, period_days, next_date)"
        " VALUES (:f, 'BICME', 366, '2026-12-10')",
        lambda r: {"f": r["facility"]},
        CHECK_VIOLATED,
    ),
    "valid: period 365 days": Case(
        "INSERT INTO maintenance_plans (facility_id, maintenance_type, period_days, next_date)"
        " VALUES (:f, 'ILACLAMA', 365, '2026-12-10')",
        lambda r: {"f": r["facility"]},
        None,
    ),
    "BR-13 record with facility and equipment": Case(
        "INSERT INTO maintenance_records (facility_id, equipment_id, performed_by,"
        " maintenance_type, maintenance_date) VALUES (:f, :eq, :u, 'BICME', '2026-11-01')",
        lambda r: {"f": r["facility"], "eq": r["serial"], "u": r["user"]},
        CHECK_VIOLATED,
    ),
    "BR-13 record without target": Case(
        "INSERT INTO maintenance_records (performed_by, maintenance_type, maintenance_date)"
        " VALUES (:u, 'BICME', '2026-11-01')",
        lambda r: {"u": r["user"]},
        CHECK_VIOLATED,
    ),
    "maintenance duration zero": Case(
        "INSERT INTO maintenance_records (facility_id, performed_by, maintenance_type,"
        " maintenance_date, duration_min) VALUES (:f, :u, 'BICME', '2026-11-01', 0)",
        lambda r: {"f": r["facility"], "u": r["user"]},
        CHECK_VIOLATED,
    ),
    "valid: FR-32 repair record on a serial unit": Case(
        "INSERT INTO maintenance_records (equipment_id, performed_by, maintenance_type,"
        " maintenance_date, duration_min) VALUES (:eq, :u, 'Onarım', '2026-11-01', 45)",
        lambda r: {"eq": r["serial"], "u": r["user"]},
        None,
    ),
    # --- fault reports ---
    "fault with equipment and facility": Case(
        "INSERT INTO fault_reports (equipment_id, facility_id, reported_by, description, severity,"
        " affected_qty) VALUES (:eq, :f, :u, 'x', 'DUSUK', 1)",
        lambda r: {"eq": r["counted"], "f": r["facility"], "u": r["user"]},
        CHECK_VIOLATED,
    ),
    "fault without target": Case(
        "INSERT INTO fault_reports (reported_by, description, severity) VALUES (:u, 'x', 'DUSUK')",
        lambda r: {"u": r["user"]},
        CHECK_VIOLATED,
    ),
    "equipment fault without affected quantity": Case(
        "INSERT INTO fault_reports (equipment_id, reported_by, description, severity)"
        " VALUES (:eq, :u, 'x', 'DUSUK')",
        lambda r: {"eq": r["counted"], "u": r["user"]},
        CHECK_VIOLATED,
    ),
    "equipment fault with affected quantity zero": Case(
        "INSERT INTO fault_reports (equipment_id, reported_by, description, severity,"
        " affected_qty) VALUES (:eq, :u, 'x', 'DUSUK', 0)",
        lambda r: {"eq": r["counted"], "u": r["user"]},
        CHECK_VIOLATED,
    ),
    "valid: facility fault without affected quantity": Case(
        "INSERT INTO fault_reports (facility_id, reported_by, description, severity)"
        " VALUES (:f, :u, 'Çim hasarı', 'YUKSEK')",
        lambda r: {"f": r["facility"], "u": r["user"]},
        None,
    ),
    # --- users and RESTRICT foreign keys (BR-15, BR-16) ---
    "duplicate user e-mail": Case(
        "INSERT INTO users (role_id, full_name, email, password_hash)"
        " VALUES (:role, 'Kopya', 'ayse@stets.local', 'x')",
        lambda r: {"role": r["role"]},
        DUPLICATE_KEY,
    ),
    "delete a category that has equipment": Case(
        "DELETE FROM categories WHERE category_id = :id",
        lambda r: {"id": r["category"]},
        ROW_IS_REFERENCED,
    ),
    "delete a user with records": Case(
        "DELETE FROM users WHERE user_id = :id", lambda r: {"id": r["user"]}, ROW_IS_REFERENCED
    ),
    "delete equipment with an assignment": Case(
        "DELETE FROM equipment WHERE equipment_id = :id",
        lambda r: {"id": r["counted"]},
        ROW_IS_REFERENCED,
    ),
    # --- Proje 3 (P3-F0) ---
    "valid: P3 member person": Case(
        "INSERT INTO persons (full_name, person_type) VALUES ('Üye Kişi', 'UYE')",
        lambda r: {},
        None,
    ),
    "P3 unknown person type": Case(
        "INSERT INTO persons (full_name, person_type) VALUES ('X Y', 'MISAFIR')",
        lambda r: {},
        DATA_TRUNCATED,
    ),
    "P3 facility closes before it opens": Case(
        "UPDATE facilities SET opens_at = '22:00:00', closes_at = '08:00:00'"
        " WHERE facility_id = :id",
        lambda r: {"id": r["facility"]},
        CHECK_VIOLATED,
    ),
    "P3 unknown area type": Case(
        "UPDATE facilities SET area_type = 'GOLF' WHERE facility_id = :id",
        lambda r: {"id": r["facility"]},
        DATA_TRUNCATED,
    ),
    "P3-H1 second active reservation on the same slot": Case(
        "INSERT INTO reservations (facility_id, member_user_id, created_by, starts_at, ends_at)"
        " VALUES (:f, :u, :u, '2027-01-05 18:00:00', '2027-01-05 19:00:00')",
        lambda r: {"f": r["facility"], "u": r["user"]},
        DUPLICATE_KEY,
    ),
    "P3 reservation ending before it starts": Case(
        "INSERT INTO reservations (facility_id, member_user_id, created_by, starts_at, ends_at)"
        " VALUES (:f, :u, :u, '2027-01-06 19:00:00', '2027-01-06 18:00:00')",
        lambda r: {"f": r["facility"], "u": r["user"]},
        CHECK_VIOLATED,
    ),
    "P3 credit use with positive hours": Case(
        "INSERT INTO credit_movements (member_user_id, pool, movement_type, hours)"
        " VALUES (:u, 'TELAFI', 'KULLANIM', 1)",
        lambda r: {"u": r["user"]},
        CHECK_VIOLATED,
    ),
    "P3 package credit without a subscription": Case(
        "INSERT INTO credit_movements (member_user_id, pool, movement_type, hours)"
        " VALUES (:u, 'PAKET', 'PAKET', 8)",
        lambda r: {"u": r["user"]},
        CHECK_VIOLATED,
    ),
    "valid: P3-Hi3 make-up hour on the account": Case(
        "INSERT INTO credit_movements (member_user_id, pool, movement_type, hours)"
        " VALUES (:u, 'TELAFI', 'TELAFI', 1)",
        lambda r: {"u": r["user"]},
        None,
    ),
    "P3 package subscription without hours": Case(
        "INSERT INTO subscriptions (member_user_id, subscription_type, starts_on, ends_on,"
        " created_by) VALUES (:u, 'PAKET', '2027-01-01', '2027-01-31', :u)",
        lambda r: {"u": r["user"]},
        CHECK_VIOLATED,
    ),
    "P3 fixed-hour subscription without a slot": Case(
        "INSERT INTO subscriptions (member_user_id, subscription_type, facility_id, starts_on,"
        " ends_on, created_by) VALUES (:u, 'SABIT_SAAT', :f, '2027-01-01', '2027-01-31', :u)",
        lambda r: {"u": r["user"], "f": r["facility"]},
        CHECK_VIOLATED,
    ),
    "P3 access pass used more than allowed": Case(
        "INSERT INTO access_passes (member_user_id, code, valid_from, valid_until, max_uses,"
        " used_count, created_by) VALUES (:u, 'P-1', '2027-01-05 17:00:00',"
        " '2027-01-05 20:00:00', 1, 2, :u)",
        lambda r: {"u": r["user"]},
        CHECK_VIOLATED,
    ),
}


@pytest.mark.parametrize("name", list(CASES))
def test_database_constraint(name: str, db_connection: Connection, rows: dict[str, int]):
    case = CASES[name]

    assert mysql_error(db_connection, case.statement, case.params(rows)) == case.expected


def test_cancelled_reservation_frees_its_slot(db_connection: Connection, rows: dict[str, int]):
    """P3-H1: only AKTIF reservations hold a slot (generated column active_starts_at)."""
    c = db_connection
    c.execute(
        text("UPDATE reservations SET status = 'IPTAL' WHERE reservation_id = :id"),
        {"id": rows["reservation"]},
    )
    statement = (
        "INSERT INTO reservations (facility_id, member_user_id, created_by, starts_at, ends_at)"
        " VALUES (:f, :u, :u, '2027-01-05 18:00:00', '2027-01-05 19:00:00')"
    )
    params = {"f": rows["facility"], "u": rows["user"]}

    assert mysql_error(c, statement, params) is None  # the slot is free again
    assert mysql_error(c, statement, params) == DUPLICATE_KEY  # but held by the new one


def test_one_person_has_at_most_one_member_account(db_connection: Connection, rows: dict[str, int]):
    c = db_connection
    c.execute(
        text("UPDATE users SET person_id = :p WHERE user_id = :u"),
        {"p": rows["person"], "u": rows["user"]},
    )
    statement = (
        "INSERT INTO users (role_id, full_name, email, password_hash, person_id)"
        " VALUES (:role, 'Üye', 'uye@stets.local', 'x', :p)"
    )

    assert mysql_error(c, statement, {"role": rows["role"], "p": rows["person"]}) == DUPLICATE_KEY


def test_connection_uses_turkish_collation_and_utc(db_connection: Connection):
    charset, collation, time_zone = db_connection.execute(
        text("SELECT @@character_set_connection, @@collation_connection, @@time_zone")
    ).one()

    assert (charset, collation, time_zone) == ("utf8mb4", "utf8mb4_turkish_ci", "+00:00")


def test_bound_parameters_compare_with_turkish_rules(db_connection: Connection):
    # Regression guard: SQLAlchemy's MySQL dialect resets the collation with `SET NAMES`;
    # app.core.database restores utf8mb4_turkish_ci on every new connection.
    row = db_connection.execute(
        text(
            "SELECT :i = :big_dotted_i, :dotless_i = :big_i,"
            " :i = :big_i, :dotless_i = :big_dotted_i"
        ),
        {"i": "i", "big_dotted_i": "İ", "dotless_i": "ı", "big_i": "I"},
    ).one()

    assert tuple(row) == (1, 1, 0, 0)


def test_current_timestamp_is_utc(db_connection: Connection):
    difference = db_connection.execute(
        text("SELECT ABS(TIMESTAMPDIFF(SECOND, CURRENT_TIMESTAMP, UTC_TIMESTAMP()))")
    ).scalar_one()

    assert difference <= 1


def test_tables_use_innodb_and_turkish_collation(db_connection: Connection):
    rows = db_connection.execute(
        text(
            "SELECT TABLE_NAME, ENGINE, TABLE_COLLATION FROM information_schema.TABLES"
            " WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME <> 'alembic_version'"
        )
    ).all()

    assert len(rows) == len(Base.metadata.tables) == 33
    assert {(engine, collation) for _, engine, collation in rows} == {
        ("InnoDB", "utf8mb4_turkish_ci")
    }


def test_text_columns_use_turkish_collation(db_connection: Connection):
    collations = set(
        db_connection.execute(
            text(
                "SELECT DISTINCT COLLATION_NAME FROM information_schema.COLUMNS"
                " WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME <> 'alembic_version'"
                " AND COLLATION_NAME IS NOT NULL"
            )
        ).scalars()
    )

    assert collations == {"utf8mb4_turkish_ci"}


def test_every_foreign_key_restricts_delete_and_update(db_connection: Connection):
    rules = db_connection.execute(
        text(
            "SELECT CONSTRAINT_NAME, DELETE_RULE, UPDATE_RULE"
            " FROM information_schema.REFERENTIAL_CONSTRAINTS"
            " WHERE CONSTRAINT_SCHEMA = DATABASE()"
        )
    ).all()
    model_fk_count = sum(len(table.foreign_keys) for table in Base.metadata.tables.values())

    assert len(rules) == model_fk_count
    assert {(delete, update) for _, delete, update in rules} == {("RESTRICT", "RESTRICT")}


def test_check_constraints_exist_in_database(db_connection: Connection):
    in_database = set(
        db_connection.execute(
            text(
                "SELECT CONSTRAINT_NAME FROM information_schema.TABLE_CONSTRAINTS"
                " WHERE TABLE_SCHEMA = DATABASE() AND CONSTRAINT_TYPE = 'CHECK'"
            )
        ).scalars()
    )

    def full_name(table_name: str, name: str) -> str:
        # The naming convention may already have been applied to the name.
        prefix = f"ck_{table_name}_"
        return name if name.startswith(prefix) else prefix + name

    in_models = {
        full_name(table.name, str(constraint.name))
        for table in Base.metadata.tables.values()
        for constraint in table.constraints
        if isinstance(constraint, CheckConstraint)
    }

    assert in_database == in_models
    assert len(in_models) == 46  # 18 from Proje 2, 17 from 0004 (P3-F0), 11 from 0006 (#175, #178)


def test_recommended_indexes_exist(db_connection: Connection):
    rows = db_connection.execute(
        text(
            "SELECT TABLE_NAME, INDEX_NAME, GROUP_CONCAT(COLUMN_NAME ORDER BY SEQ_IN_INDEX)"
            " FROM information_schema.STATISTICS WHERE TABLE_SCHEMA = DATABASE()"
            " GROUP BY TABLE_NAME, INDEX_NAME"
        )
    ).all()
    indexes = {(table, columns) for table, _, columns in rows}

    expected = {
        ("equipment", "category_id"),
        ("equipment", "name"),
        ("equipment", "status"),
        ("stock_movements", "equipment_id,movement_date"),
        ("assignments", "person_id,status"),
        ("assignments", "status,due_date"),
        ("maintenance_plans", "next_date,is_active"),
        ("maintenance_records", "facility_id,maintenance_date"),
        ("fault_reports", "status"),
        ("alerts", "status,alert_type"),
        ("audit_logs", "created_at"),
    }
    assert expected <= indexes


def test_turkish_case_insensitive_search_on_columns(db_connection: Connection):
    c = db_connection
    category = insert(c, "INSERT INTO categories (category_name) VALUES ('Arama Testi')")
    for name in ("Şort", "İstanbul Forması", "Ilık Su Matarası", "Islak Mendil"):
        insert(
            c,
            "INSERT INTO equipment (category_id, name, track_type, unit, min_stock)"
            " VALUES (:cat, :name, 'SAYIMLI', 'adet', 0)",
            cat=category,
            name=name,
        )

    def search(term: str) -> set[str]:
        return set(
            c.execute(
                text(
                    "SELECT name FROM equipment WHERE category_id = :cat"
                    " AND name LIKE CONCAT('%', :term, '%')"
                ),
                {"cat": category, "term": term},
            ).scalars()
        )

    assert search("şort") == {"Şort"}
    assert search("istanbul") == {"İstanbul Forması"}
    assert search("ılık") == {"Ilık Su Matarası"}
    # Turkish rules: dotted "i" does not match dotless "I".
    assert search("ilik") == set()
