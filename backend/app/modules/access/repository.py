"""QR entry/exit — database access. Owner: Kusai (P3-K4). Only this package imports it."""

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.models import User
from app.modules.access.models import AccessDirection, AccessPass, AccessPoint


def add[Model](session: Session, row: Model) -> Model:
    session.add(row)
    session.flush()
    return row


def get_user(session: Session, user_id: int, *, for_update: bool = False) -> User | None:
    return session.get(User, user_id, with_for_update=for_update)


def active_points(session: Session, facility_ids: list[int]) -> list[AccessPoint]:
    statement = select(AccessPoint).where(
        AccessPoint.facility_id.in_(facility_ids), AccessPoint.is_active.is_(True)
    )
    return list(session.scalars(statement))


def point_by_code(session: Session, code: str) -> AccessPoint | None:
    return session.scalar(select(AccessPoint).where(AccessPoint.code == code))


def deactivate_points(session: Session, facility_id: int, direction: AccessDirection) -> None:
    session.execute(
        update(AccessPoint)
        .where(
            AccessPoint.facility_id == facility_id,
            AccessPoint.direction == direction,
            AccessPoint.is_active.is_(True),
        )
        .values(is_active=False)
    )


def get_pass(session: Session, pass_id: int) -> AccessPass | None:
    return session.get(AccessPass, pass_id)


def pass_by_code_for_update(session: Session, code: str) -> AccessPass | None:
    """Locked, so two gates cannot both take the last use."""
    return session.scalar(select(AccessPass).where(AccessPass.code == code).with_for_update())
