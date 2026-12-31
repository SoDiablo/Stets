"""Shared test fixtures (owner: Kusai).

Database tests run against a real MySQL test database (DB_TEST_NAME). At the start of the test
session the test database is dropped, recreated with utf8mb4_turkish_ci and migrated to head.
Each test then runs inside a transaction that is rolled back, so tests never see each other's data.
"""

import re
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, Engine, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import CHARSET, COLLATION, build_url, create_db_engine, get_db
from app.core.models import RoleName, User
from app.main import app
from app.modules.users import service as users_service
from tests.clients import ApiClient, new_client
from tests.factories import make_user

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


# --- API clients -------------------------------------------------------------------------------
#
#   def test_create_assignment(depo_client, db_session):
#       response = depo_client.post("/api/v1/assignments", json={...})
#       assert response.status_code == 201
#       assert response.json()["issued_by"] == depo_client.user.user_id
#
# All clients share the test's `db_session`, so rows created with the factories are visible to
# the API and everything is rolled back after the test.


@pytest.fixture
def _api_on_test_db(db_session: Session) -> Iterator[None]:
    app.dependency_overrides[get_db] = lambda: db_session
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.fixture(autouse=True)
def _fresh_registration_limit() -> None:
    """Every test client has the same IP; the limit must not carry over between tests."""
    users_service._register_attempts.clear()


@pytest.fixture
def client(_api_on_test_db: None) -> ApiClient:
    """Anonymous API client (no session)."""
    return new_client()


@pytest.fixture
def client_as(_api_on_test_db: None, db_session: Session) -> Callable[..., ApiClient]:
    """`client_as(RoleName.DEPO_SORUMLUSU)` → client logged in as a new user of that role.

    `client_as(user=existing_user)` logs in an existing user. Extra keyword arguments go to
    `make_user` (e.g. `full_name=...`). Each call returns an independent client (own cookies).
    """

    def build(role: RoleName = RoleName.YONETICI, *, user: User | None = None, **user_fields):
        return new_client(user or make_user(db_session, role, **user_fields))

    return build


@pytest.fixture
def yonetici_client(client_as: Callable[..., ApiClient]) -> ApiClient:
    """Logged in as a Yönetici."""
    return client_as(RoleName.YONETICI)


@pytest.fixture
def depo_client(client_as: Callable[..., ApiClient]) -> ApiClient:
    """Logged in as a Depo Sorumlusu."""
    return client_as(RoleName.DEPO_SORUMLUSU)


@pytest.fixture
def teknik_client(client_as: Callable[..., ApiClient]) -> ApiClient:
    """Logged in as a Teknik Personel."""
    return client_as(RoleName.TEKNIK_PERSONEL)


@pytest.fixture(params=list(RoleName), ids=lambda role: role.value)
def role_client(request: pytest.FixtureRequest, client_as: Callable[..., ApiClient]) -> ApiClient:
    """Runs the test once per role: `role_client.user.role.role_name` tells which one."""
    return client_as(request.param)
