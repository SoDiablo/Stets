"""Seed data tests (M1-KUS-02): fictional demo users per role and initial categories."""

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import Engine, delete, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.models import Role, User
from app.core.security import verify_password
from app.modules.inventory.models import Category
from app.seed import CATEGORY_NAMES, DEMO_USERS, SeedError, demo_password_from, seed_demo_data
from tests.conftest import safe_test_database_name

PASSWORD = "demo-password-1"
BACKEND_DIR = Path(__file__).resolve().parents[2]


def make_settings(**overrides) -> Settings:
    return Settings(_env_file=None, db_password="x", jwt_secret="y", **overrides)


def test_seed_creates_one_user_per_role_and_categories(db_session: Session):
    result = seed_demo_data(db_session, PASSWORD)

    users = db_session.execute(
        select(User.email, Role.role_name, User.password_hash, User.is_active).join(
            Role, Role.role_id == User.role_id
        )
    ).all()
    categories = set(db_session.scalars(select(Category.category_name)))

    assert (result.users_created, result.categories_created) == (3, 6)
    assert {(email, role) for email, role, _, _ in users} == {
        ("yonetici@stets.local", "YONETICI"),
        ("depo@stets.local", "DEPO_SORUMLUSU"),
        ("teknik@stets.local", "TEKNIK_PERSONEL"),
    }
    assert all(password_hash.startswith("$2b$12$") for _, _, password_hash, _ in users)
    assert all(verify_password(PASSWORD, password_hash) for _, _, password_hash, _ in users)
    assert all(is_active for *_, is_active in users)
    assert categories == set(CATEGORY_NAMES)


def test_seed_is_idempotent(db_session: Session):
    seed_demo_data(db_session, PASSWORD)
    second = seed_demo_data(db_session, PASSWORD)

    assert (second.users_created, second.categories_created) == (0, 0)
    assert db_session.scalar(select(func.count()).select_from(User)) == 3
    assert db_session.scalar(select(func.count()).select_from(Category)) == 6


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"app_env": "production", "app_demo_password": "long-enough"}, "production"),
        ({}, "APP_DEMO_PASSWORD"),
        ({"app_demo_password": "short"}, "at least 8"),
    ],
)
def test_seed_is_refused(overrides: dict, message: str):
    with pytest.raises(SeedError, match=message):
        demo_password_from(make_settings(**overrides))


def test_seed_accepts_development_password():
    assert demo_password_from(make_settings(app_demo_password="long-enough")) == "long-enough"


# --- The commands themselves ----------------------------------------------------------------------


@pytest.fixture
def remove_seed_rows(migrated_engine: Engine) -> Iterator[None]:
    """A command commits for real, so its rows are removed by hand from the shared test database."""
    yield
    with migrated_engine.begin() as connection:
        emails = [email for _, email, _, _ in DEMO_USERS]
        connection.execute(delete(User).where(User.email.in_(emails)))
        connection.execute(delete(Category).where(Category.category_name.in_(CATEGORY_NAMES)))


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        (["app.seed"], "Seed complete: 3 user(s) and 6 category(ies) created."),
        (["app.demo", "--check"], "1. [hazır] Kullanıcılar"),
    ],
    ids=["seed", "demo-check"],
)
def test_command_runs_in_a_fresh_process(
    remove_seed_rows: None, settings: Settings, command: list[str], expected: str
):
    """This process has every model loaded already, so only a new one shows a missing import."""
    result = subprocess.run(  # noqa: S603  (fixed commands above, no outside input)
        [sys.executable, "-m", *command],
        cwd=BACKEND_DIR,
        env={
            **os.environ,
            "APP_ENV": "development",
            "APP_DEMO_PASSWORD": PASSWORD,
            "DB_NAME": safe_test_database_name(settings),
            "PYTHONUTF8": "1",
        },
        capture_output=True,
        encoding="utf-8",
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert expected in result.stdout
    assert PASSWORD not in result.stdout + result.stderr
