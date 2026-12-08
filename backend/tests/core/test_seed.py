"""Seed data tests (M1-KUS-02): fictional demo users per role and initial categories."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.models import Role, User
from app.core.security import verify_password
from app.modules.inventory.models import Category
from app.seed import CATEGORY_NAMES, SeedError, demo_password_from, seed_demo_data

PASSWORD = "demo-password-1"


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
