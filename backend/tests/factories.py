"""Test data helpers (owner: Kusai). Factories for every table follow in M1-KUS-05.

from tests.factories import TEST_PASSWORD, make_user

user = make_user(db_session, RoleName.DEPO_SORUMLUSU)
"""

import itertools
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import Role, RoleName, User
from app.core.security import hash_password

TEST_PASSWORD = "Test-Parola-2026"

_user_numbers = itertools.count(1)


@lru_cache
def cached_password_hash(password: str) -> str:
    """bcrypt cost 12 takes ~0.25 s; hash each test password only once per test run."""
    return hash_password(password)


def role_id(session: Session, role: RoleName) -> int:
    found = session.scalar(select(Role.role_id).where(Role.role_name == role.value))
    if found is None:
        raise LookupError(f"role {role} is missing; roles are seeded by migration 0001")
    return found


def make_user(
    session: Session,
    role: RoleName = RoleName.YONETICI,
    *,
    email: str | None = None,
    full_name: str = "Test Kullanıcı",
    password: str = TEST_PASSWORD,
    is_active: bool = True,
) -> User:
    """Insert a user inside the test transaction and return it (role loaded)."""
    user = User(
        role_id=role_id(session, role),
        full_name=full_name,
        email=email or f"{role.value.lower()}-{next(_user_numbers)}@test.local",
        password_hash=cached_password_hash(password),
        is_active=is_active,
    )
    session.add(user)
    session.flush()
    session.refresh(user)
    return user
