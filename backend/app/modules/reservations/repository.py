"""Reservations — database access. Owner: Hussam (P3-H1). Only this package imports it.

Queries only, no business rules. Nothing is deleted: a reservation changes status.
"""

from collections.abc import Collection
from datetime import datetime

from sqlalchemy import Select, func, select, update
from sqlalchemy.orm import Session, aliased

from app.core.models import User
from app.modules.reservations.models import (
    EquipmentRequestStatus,
    Reservation,
    ReservationEquipmentRequest,
    ReservationStatus,
)


def get_user(session: Session, user_id: int, *, for_update: bool = False) -> User | None:
    return session.get(User, user_id, with_for_update=for_update)


def get_reservation(
    session: Session, reservation_id: int, *, for_update: bool = False
) -> Reservation | None:
    return session.get(
        Reservation, reservation_id, with_for_update=for_update, populate_existing=for_update
    )


def add_all(session: Session, rows: list[Reservation]) -> None:
    session.add_all(rows)
    session.flush()


def active_overlapping(
    session: Session,
    facility_id: int,
    starts_at: datetime,
    ends_at: datetime,
    *,
    for_update: bool = False,
) -> list[Reservation]:
    """AKTIF reservations of the area that overlap [starts_at, ends_at), earliest first.

    `for_update` also reads rows committed after this transaction's snapshot was taken.
    """
    statement = (
        select(Reservation)
        .where(
            Reservation.facility_id == facility_id,
            Reservation.status == ReservationStatus.AKTIF,
            Reservation.starts_at < ends_at,
            Reservation.ends_at > starts_at,
        )
        .order_by(Reservation.starts_at, Reservation.reservation_id)
    )
    if for_update:
        statement = statement.with_for_update().execution_options(populate_existing=True)
    return list(session.scalars(statement))


def active_not_started_for_update(
    session: Session,
    now: datetime,
    *,
    subscription_id: int | None,
    reservation_ids: Collection[int] | None,
) -> list[Reservation]:
    statement = select(Reservation).where(
        Reservation.status == ReservationStatus.AKTIF, Reservation.starts_at > now
    )
    if subscription_id is not None:
        statement = statement.where(Reservation.subscription_id == subscription_id)
    else:
        statement = statement.where(Reservation.reservation_id.in_(reservation_ids or ()))
    return list(
        session.scalars(
            statement.order_by(Reservation.starts_at, Reservation.reservation_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )


def cancel_open_equipment_requests(session: Session, reservation_ids: Collection[int]) -> None:
    session.execute(
        update(ReservationEquipmentRequest)
        .where(
            ReservationEquipmentRequest.reservation_id.in_(reservation_ids),
            ReservationEquipmentRequest.status.in_(
                (EquipmentRequestStatus.BEKLIYOR, EquipmentRequestStatus.ATANDI)
            ),
        )
        .values(status=EquipmentRequestStatus.IPTAL)
    )


def for_member(session: Session, member_user_id: int) -> list[Reservation]:
    return list(
        session.scalars(
            select(Reservation)
            .where(Reservation.member_user_id == member_user_id)
            .order_by(Reservation.starts_at, Reservation.reservation_id)
        )
    )


def reservations_query(
    *,
    facility_id: int | None = None,
    starts_from: datetime | None = None,
    starts_before: datetime | None = None,
    status: ReservationStatus | None = None,
) -> Select[tuple[Reservation, str, str]]:
    """(reservation, member name, name of who booked), earliest first."""
    member, creator = aliased(User), aliased(User)
    statement = (
        select(Reservation, member.full_name, creator.full_name)
        .join(member, member.user_id == Reservation.member_user_id)
        .join(creator, creator.user_id == Reservation.created_by)
        .order_by(Reservation.starts_at, Reservation.reservation_id)
    )
    if facility_id is not None:
        statement = statement.where(Reservation.facility_id == facility_id)
    if starts_from is not None:
        statement = statement.where(Reservation.starts_at >= starts_from)
    if starts_before is not None:
        statement = statement.where(Reservation.starts_at < starts_before)
    if status is not None:
        statement = statement.where(Reservation.status == status)
    return statement


def count_starting(
    session: Session,
    starts_from: datetime,
    starts_before: datetime,
    *,
    without: Collection[ReservationStatus],
) -> int:
    return (
        session.scalar(
            select(func.count()).where(
                Reservation.starts_at >= starts_from,
                Reservation.starts_at < starts_before,
                Reservation.status.not_in(without),
            )
        )
        or 0
    )
