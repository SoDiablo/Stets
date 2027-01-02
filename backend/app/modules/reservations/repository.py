"""Reservations — database access. Owner: Hussam (P3-H1). Only this package imports it.

Queries only, no business rules. Nothing is deleted: a reservation changes status.
"""

from collections.abc import Collection
from datetime import datetime

from sqlalchemy import Select, and_, func, or_, select, update
from sqlalchemy.dialects.mysql import insert
from sqlalchemy.orm import Session, aliased

from app.core.models import Role, RoleName, User
from app.modules.facilities.facilities.service import AreaType
from app.modules.reservations.models import (
    AreaEquipmentLimit,
    EquipmentRequestStatus,
    Reservation,
    ReservationEquipmentRequest,
    ReservationStatus,
)


def get_user(session: Session, user_id: int, *, for_update: bool = False) -> User | None:
    # Only the user row: the joined role row is shared by every member, and would queue them all.
    return session.get(User, user_id, with_for_update={"of": User} if for_update else None)


def get_reservation(
    session: Session, reservation_id: int, *, for_update: bool = False
) -> Reservation | None:
    return session.get(
        Reservation, reservation_id, with_for_update=for_update, populate_existing=for_update
    )


def add_all(session: Session, rows: list[Reservation] | list[ReservationEquipmentRequest]) -> None:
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


def ended_active_for_update(session: Session, now: datetime) -> list[Reservation]:
    return list(
        session.scalars(
            select(Reservation)
            .where(Reservation.status == ReservationStatus.AKTIF, Reservation.ends_at <= now)
            .order_by(Reservation.ends_at, Reservation.reservation_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )


def cancel_waiting_requests(session: Session, reservation_ids: Collection[int]) -> None:
    session.execute(
        update(ReservationEquipmentRequest)
        .where(
            ReservationEquipmentRequest.reservation_id.in_(reservation_ids),
            ReservationEquipmentRequest.status == EquipmentRequestStatus.BEKLIYOR,
        )
        .values(status=EquipmentRequestStatus.IPTAL)
    )


OPEN_REQUEST = (EquipmentRequestStatus.BEKLIYOR, EquipmentRequestStatus.ATANDI)


def open_requests_for_update(
    session: Session, reservation_ids: Collection[int]
) -> list[ReservationEquipmentRequest]:
    """BEKLIYOR and ATANDI, ordered by product: the order in which stock rows are locked."""
    return list(
        session.scalars(
            select(ReservationEquipmentRequest)
            .where(
                ReservationEquipmentRequest.reservation_id.in_(reservation_ids),
                ReservationEquipmentRequest.status.in_(OPEN_REQUEST),
            )
            .order_by(
                ReservationEquipmentRequest.equipment_id, ReservationEquipmentRequest.request_id
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    )


def get_request(
    session: Session, request_id: int, *, for_update: bool = False
) -> ReservationEquipmentRequest | None:
    return session.get(
        ReservationEquipmentRequest,
        request_id,
        with_for_update=for_update,
        populate_existing=for_update,
    )


def requests_of(
    session: Session, reservation_ids: Collection[int]
) -> list[ReservationEquipmentRequest]:
    return list(
        session.scalars(
            select(ReservationEquipmentRequest)
            .where(ReservationEquipmentRequest.reservation_id.in_(reservation_ids))
            .order_by(ReservationEquipmentRequest.request_id)
        )
    )


def requests_query(
    now: datetime, *, open_only: bool
) -> Select[tuple[ReservationEquipmentRequest, Reservation, str]]:
    """(request, reservation, member name), earliest reservation first."""
    statement = (
        select(ReservationEquipmentRequest, Reservation, User.full_name)
        .join(Reservation, Reservation.reservation_id == ReservationEquipmentRequest.reservation_id)
        .join(User, User.user_id == Reservation.member_user_id)
    )
    if not open_only:
        return statement.order_by(
            Reservation.starts_at.desc(), ReservationEquipmentRequest.request_id.desc()
        )
    return statement.where(
        or_(
            ReservationEquipmentRequest.status == EquipmentRequestStatus.BEKLIYOR,
            and_(
                ReservationEquipmentRequest.status == EquipmentRequestStatus.ATANDI,
                ReservationEquipmentRequest.note.is_not(None),
                ReservationEquipmentRequest.decided_at.is_(None),
                Reservation.status == ReservationStatus.AKTIF,
                Reservation.starts_at > now,
            ),
        )
    ).order_by(Reservation.starts_at, ReservationEquipmentRequest.request_id)


def count_waiting_requests(session: Session, now: datetime) -> int:
    """The rows of the open list: the dashboard card and the list it opens share one rule."""
    waiting = requests_query(now, open_only=True).order_by(None)
    return session.scalar(waiting.with_only_columns(func.count(), maintain_column_froms=True)) or 0


def active_depo_user_ids(session: Session) -> list[int]:
    return list(
        session.scalars(
            select(User.user_id)
            .join(Role, Role.role_id == User.role_id)
            .where(Role.role_name == RoleName.DEPO_SORUMLUSU, User.is_active)
            .order_by(User.user_id)
        )
    )


def equipment_limits(
    session: Session, area_type: AreaType | None = None
) -> list[AreaEquipmentLimit]:
    statement = select(AreaEquipmentLimit).order_by(
        AreaEquipmentLimit.area_type, AreaEquipmentLimit.limit_id
    )
    if area_type is not None:
        statement = statement.where(AreaEquipmentLimit.area_type == area_type)
    return list(session.scalars(statement))


def equipment_limit(
    session: Session, area_type: AreaType, equipment_id: int
) -> AreaEquipmentLimit | None:
    return session.scalar(
        select(AreaEquipmentLimit)
        .where(
            AreaEquipmentLimit.area_type == area_type,
            AreaEquipmentLimit.equipment_id == equipment_id,
        )
        .execution_options(populate_existing=True)
    )


def save_equipment_limit(
    session: Session, area_type: AreaType, equipment_id: int, max_qty: int
) -> AreaEquipmentLimit:
    """Insert or change in one statement, so two people saving at once cannot collide."""
    session.execute(
        insert(AreaEquipmentLimit)
        .values(area_type=area_type, equipment_id=equipment_id, max_qty=max_qty)
        .on_duplicate_key_update(max_qty=max_qty)
    )
    return equipment_limit(session, area_type, equipment_id)


def by_ids(session: Session, reservation_ids: Collection[int]) -> list[Reservation]:
    return list(
        session.scalars(select(Reservation).where(Reservation.reservation_id.in_(reservation_ids)))
    )


def for_member(session: Session, member_user_id: int) -> list[Reservation]:
    return list(
        session.scalars(
            select(Reservation)
            .where(Reservation.member_user_id == member_user_id)
            .order_by(Reservation.starts_at, Reservation.reservation_id)
        )
    )


#: Reservations of a day that do not take place.
NOT_HELD = (ReservationStatus.IPTAL, ReservationStatus.ERTELENDI)


def reservations_query(
    *,
    facility_id: int | None = None,
    starts_from: datetime | None = None,
    starts_before: datetime | None = None,
    status: ReservationStatus | None = None,
    without: Collection[ReservationStatus] = (),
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
    if without:
        statement = statement.where(Reservation.status.not_in(without))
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
