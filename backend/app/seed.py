"""Development seed data: one fictional user per role and the initial product categories.

Usage (in backend/, after `alembic upgrade head`):

    python -m app.seed

The demo password comes from APP_DEMO_PASSWORD; seeding is refused when APP_ENV=production.
Running it again creates nothing new. Roles themselves are created by the initial migration.
"""

import sys
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

import app.models  # noqa: F401  (registers every table on Base.metadata)
from app.core.config import Settings, get_settings
from app.core.database import get_sessionmaker
from app.core.models import Role, RoleName, User
from app.core.security import hash_password
from app.modules.inventory.models import Category

# Team policy (proposal P-01, approved): passwords have at least 8 characters.
MIN_PASSWORD_LENGTH = 8

# Fictional identities only (D-23).
DEMO_USERS: tuple[tuple[str, str, RoleName, str], ...] = (
    ("Ayşe Yılmaz", "yonetici@stets.local", RoleName.YONETICI, "0532 000 00 11"),
    ("Ahmet Demir", "depo@stets.local", RoleName.DEPO_SORUMLUSU, "0532 000 00 12"),
    ("Zeynep Arslan", "teknik@stets.local", RoleName.TEKNIK_PERSONEL, "0532 000 00 13"),
)

# FR-07 example categories, plus Aksesuar and Tekstil as demo data (team policy P-10).
CATEGORY_NAMES: tuple[str, ...] = (
    "Krampon",
    "Top",
    "Forma",
    "Antrenman Malzemesi",
    "Aksesuar",
    "Tekstil",
)


class SeedError(Exception):
    pass


@dataclass(frozen=True)
class SeedResult:
    users_created: int
    categories_created: int


def demo_password_from(settings: Settings) -> str:
    """Return the demo password, or raise SeedError if seeding is not allowed."""
    if settings.app_env == "production":
        raise SeedError("demo data must not be created when APP_ENV=production")
    if settings.app_demo_password is None:
        raise SeedError("set APP_DEMO_PASSWORD in .env (see .env.example)")
    password = settings.app_demo_password.get_secret_value()
    if len(password) < MIN_PASSWORD_LENGTH:
        raise SeedError(f"APP_DEMO_PASSWORD must have at least {MIN_PASSWORD_LENGTH} characters")
    return password


def seed_demo_data(session: Session, demo_password: str) -> SeedResult:
    """Insert missing demo users and categories. Flushes; the caller commits."""
    role_ids = {role.role_name: role.role_id for role in session.scalars(select(Role))}
    missing_roles = {role.value for role in RoleName} - role_ids.keys()
    if missing_roles:
        raise SeedError(f"roles missing ({', '.join(sorted(missing_roles))}); run migrations first")

    users_created = 0
    for full_name, email, role, phone in DEMO_USERS:
        if session.scalar(select(User.user_id).where(User.email == email)) is None:
            session.add(
                User(
                    full_name=full_name,
                    email=email,
                    phone=phone,
                    role_id=role_ids[role.value],
                    password_hash=hash_password(demo_password),
                )
            )
            users_created += 1

    categories_created = 0
    for name in CATEGORY_NAMES:
        existing = select(Category.category_id).where(Category.category_name == name)
        if session.scalar(existing) is None:
            session.add(Category(category_name=name))
            categories_created += 1

    session.flush()
    return SeedResult(users_created=users_created, categories_created=categories_created)


def main() -> int:
    try:
        password = demo_password_from(get_settings())
        with get_sessionmaker().begin() as session:
            result = seed_demo_data(session, password)
    except SeedError as error:
        print(f"Seed refused: {error}", file=sys.stderr)
        return 1

    print(
        f"Seed complete: {result.users_created} user(s) and "
        f"{result.categories_created} category(ies) created."
    )
    for _, email, role, _ in DEMO_USERS:
        print(f"  {role.value:<16} {email}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
