"""QR entry/exit — database access. Owner: Kusai (P3-K4). Only this package imports it."""

from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.audit import AuditAction
from app.core.models import AuditLog, User
from app.modules.access.models import (
    AccessDirection,
    AccessLog,
    AccessPass,
    AccessPoint,
    AccessResult,
)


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


ACCEPTED = AccessLog.result == AccessResult.KABUL
NEWEST_FIRST = (AccessLog.created_at.desc(), AccessLog.log_id.desc())


def last_accepted_for_update(session: Session, member_user_id: int) -> AccessLog | None:
    """The newest accepted log of the member. A locking read: a plain one would use the snapshot
    from before the wait for the member's lock and miss what the other gate has just written."""
    return session.scalar(
        select(AccessLog)
        .where(AccessLog.member_user_id == member_user_id, ACCEPTED)
        .order_by(*NEWEST_FIRST)
        .limit(1)
        .with_for_update()
    )


def attended(
    session: Session,
    reservation_id: int,
    member_user_id: int,
    facility_id: int,
    starts_at: datetime,
) -> bool:
    """Entered with this reservation, or was still inside the area when it started (two bookings
    in a row need only one entry)."""
    entered = session.scalar(
        select(AccessLog.log_id)
        .where(
            AccessLog.member_user_id == member_user_id,
            AccessLog.reservation_id == reservation_id,
            AccessLog.direction == AccessDirection.GIRIS,
            ACCEPTED,
        )
        .limit(1)
    )
    if entered is not None:
        return True
    last = session.scalar(
        select(AccessLog)
        .where(
            AccessLog.member_user_id == member_user_id,
            AccessLog.created_at <= starts_at,
            ACCEPTED,
        )
        .order_by(*NEWEST_FIRST)
        .limit(1)
    )
    return (
        last is not None
        and last.direction == AccessDirection.GIRIS
        and last.facility_id == facility_id
    )


def open_entries(session: Session, before: datetime | None = None) -> list[AccessLog]:
    """The entry of every member who is inside now, earliest first; `before`: entered before it."""
    position = (
        func.row_number()
        .over(partition_by=AccessLog.member_user_id, order_by=NEWEST_FIRST)
        .label("position")
    )
    newest = select(AccessLog.log_id, position).where(ACCEPTED).subquery()
    statement = (
        select(AccessLog)
        .join(newest, newest.c.log_id == AccessLog.log_id)
        .where(newest.c.position == 1, AccessLog.direction == AccessDirection.GIRIS)
        .order_by(AccessLog.created_at, AccessLog.log_id)
    )
    if before is not None:
        statement = statement.where(AccessLog.created_at < before)
    return list(session.scalars(statement))


def logs_of(session: Session, member_user_id: int) -> list[AccessLog]:
    statement = select(AccessLog).where(AccessLog.member_user_id == member_user_id)
    return list(session.scalars(statement.order_by(AccessLog.log_id.desc())))


def accepted_since(session: Session, member_user_id: int, since: datetime) -> list[AccessLog]:
    """Accepted entries and exits since then, oldest first. When the first one is an exit, or there
    is none, the entry it belongs to (made before `since`) comes first."""
    mine = (AccessLog.member_user_id == member_user_id, ACCEPTED)
    logs = list(
        session.scalars(
            select(AccessLog)
            .where(*mine, AccessLog.created_at >= since)
            .order_by(AccessLog.created_at, AccessLog.log_id)
        )
    )
    if logs and logs[0].direction == AccessDirection.GIRIS:
        return logs
    before = session.scalar(
        select(AccessLog)
        .where(*mine, AccessLog.created_at < since)
        .order_by(*NEWEST_FIRST)
        .limit(1)
    )
    if before is not None and before.direction == AccessDirection.GIRIS:
        logs.insert(0, before)
    return logs


def closed_by(session: Session, log_ids: list[int], entity: str) -> dict[int, int | None]:
    """The exits made without a scan: log id -> the staff user, None = the system."""
    statement = select(AuditLog.entity_id, AuditLog.user_id).where(
        AuditLog.entity_type == entity,
        AuditLog.entity_id.in_(log_ids),
        AuditLog.action == AuditAction.ACCESS_ENTRY_CLOSED,
    )
    return {log_id: user_id for log_id, user_id in session.execute(statement)}


def pass_ids_of(session: Session, member_user_id: int) -> list[int]:
    statement = select(AccessPass.pass_id).where(AccessPass.member_user_id == member_user_id)
    return list(session.scalars(statement))
