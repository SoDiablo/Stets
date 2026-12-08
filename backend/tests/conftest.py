"""Shared test fixtures (owner: Kusai).

Database tests run against a real MySQL test database (DB_TEST_NAME). At the start of the test
session the test database is dropped, recreated with utf8mb4_turkish_ci and migrated to head.
Each test then runs inside a transaction that is rolled back, so tests never see each other's data.
"""

import re
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import CHARSET, COLLATION, build_url, create_db_engine, get_db
from app.main import app

BACKEND_DIR = Path(__file__).resolve().parents[1]
_SAFE_DATABASE_NAME = re.compile(r"[A-Za-z0-9_]+")


def safe_test_database_name(settings: Settings) -> str:
    """Refuse anything that is not clearly a separate test database."""
    name = settings.db_test_name
    if (
        not _SAFE_DATABASE_NAME.fullmatch(name)
        or not name.endswith("_test")
        or name == settings.db_name
    ):
        raise RuntimeError(
            f"DB_TEST_NAME={name!r} must end with '_test', differ from DB_NAME and contain only "
            "letters, digits and underscores."
        )
    return name


def recreate_test_database(settings: Settings) -> None:
    name = safe_test_database_name(settings)
    server = create_db_engine(build_url(settings, database=""))
    try:
        with server.connect() as connection:
            # Identifiers cannot be bound parameters; `name` is validated above.
            connection.execute(text(f"DROP DATABASE IF EXISTS `{name}`"))
            connection.execute(
                text(f"CREATE DATABASE `{name}` CHARACTER SET {CHARSET} COLLATE {COLLATION}")
            )
    finally:
        server.dispose()


def make_test_engine(settings: Settings) -> Engine:
    return create_db_engine(build_url(settings, database=safe_test_database_name(settings)))


def alembic_config(connection: Connection) -> Config:
    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.attributes["connection"] = connection
    config.attributes["configure_logger"] = False
    return config


@pytest.fixture(scope="session")
def settings() -> Settings:
    return get_settings()


@pytest.fixture(scope="session")
def migrated_engine(settings: Settings) -> Iterator[Engine]:
    """Fresh test database, migrated to head (includes the seeded roles)."""
    recreate_test_database(settings)
    engine = make_test_engine(settings)
    with engine.begin() as connection:
        command.upgrade(alembic_config(connection), "head")
    yield engine
    engine.dispose()


@pytest.fixture
def db_connection(migrated_engine: Engine) -> Iterator[Connection]:
    """Connection inside a transaction that is always rolled back."""
    with migrated_engine.connect() as connection:
        transaction = connection.begin()
        try:
            yield connection
        finally:
            transaction.rollback()


@pytest.fixture
def db_session(db_connection: Connection) -> Iterator[Session]:
    """ORM session on the rolled-back connection; commits become savepoints."""
    session = Session(bind=db_connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()


# --- API client --------------------------------------------------------------------------------


@pytest.fixture
def client(db_session: Session) -> Iterator[TestClient]:
    """API client on the test database (the request session is the test's `db_session`).

    `https://` so the Secure session cookie is sent back like a browser would (D-11).
    """
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        yield TestClient(app, base_url="https://testserver")
    finally:
        app.dependency_overrides.pop(get_db, None)
