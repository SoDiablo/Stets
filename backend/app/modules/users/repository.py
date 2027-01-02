"""Database access for roles and users. Owner: Kusai — M2-KUS-01.

Users are made passive through `is_active` (BR-16); only a never-used account can be deleted
(core/deletion.py, #178).
"""

from collections.abc import Collection
from typing import Any

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import Session

from app.core.audit import AuditAction
from app.core.models import AuditLog, Role, RoleName, User
from app.core.phone import phone_contains
from app.core.security import normalize_email
from app.modules.users.models import MemberPhoto

SORT_FIELDS: dict[str, Any] = {
    "full_name": User.full_name,
    "email": User.email,
    "created_at": User.created_at,
}


def list_roles(session: Session) -> list[Role]:
    return list(session.scalars(select(Role).order_by(Role.role_id)))


def get_role(session: Session, role_id: int) -> Role | None:
    return session.get(Role, role_id)


def get_role_by_name(session: Session, role: RoleName) -> Role:
    return session.scalars(select(Role).where(Role.role_name == role.value)).one()


def get_user(session: Session, user_id: int, *, for_update: bool = False) -> User | None:
    return session.get(User, user_id, with_for_update=for_update)


def email_taken(session: Session, email: str, *, except_user_id: int | None = None) -> bool:
    statement = select(User.user_id).where(User.email == email)
    if except_user_id is not None:
        statement = statement.where(User.user_id != except_user_id)
    return session.scalar(statement.limit(1)) is not None


def users_query(
    q: str | None = None, role: RoleName | None = None, is_active: bool | None = None
) -> Select[Any]:
    """Filtered user list (without order). Name search uses the column's utf8mb4_turkish_ci
    collation (D-27); e-mail addresses are stored lower-case, so the term is lowered in Python."""
    statement = select(User)
    term = (q or "").strip()
    if term:
        matches = [
            User.full_name.contains(term, autoescape=True),
            User.email.contains(normalize_email(term), autoescape=True),
        ]
        by_phone = phone_contains(User.phone, term)
        if by_phone is not None:
            matches.append(by_phone)
        statement = statement.where(or_(*matches))
    if role is not None:
        statement = statement.join(User.role).where(Role.role_name == role.value)
    if is_active is not None:
        statement = statement.where(User.is_active.is_(is_active))
    return statement


def active_yonetici_ids(session: Session) -> list[int]:
    statement = select(User.user_id).join(User.role)
    return list(
        session.scalars(statement.where(Role.role_name == RoleName.YONETICI, User.is_active))
    )


def users_by_id(session: Session, user_ids: Collection[int]) -> dict[int, User]:
    rows = session.scalars(select(User).where(User.user_id.in_(user_ids)))
    return {user.user_id: user for user in rows}


def person_ids(session: Session, user_ids: Collection[int]) -> dict[int, int]:
    """Person record -> member account."""
    statement = select(User.person_id, User.user_id).where(
        User.user_id.in_(user_ids), User.person_id.is_not(None)
    )
    return dict(session.execute(statement).tuples().all())


def created_own_person(session: Session, user_id: int) -> bool:
    """True when the person record was opened together with this member account."""
    details = session.scalar(
        select(AuditLog.details).where(
            AuditLog.entity_type == "user",
            AuditLog.entity_id == user_id,
            AuditLog.action == AuditAction.USER_CREATED,
        )
    )
    return bool(details) and details.get("existing_person") is False


def get_photo(session: Session, user_id: int) -> MemberPhoto | None:
    return session.get(MemberPhoto, user_id)


def remove_photo(session: Session, photo: MemberPhoto) -> None:
    session.delete(photo)
    session.flush()


def add_user(session: Session, user: User) -> User:
    session.add(user)
    session.flush()
    session.refresh(user)
    return user
