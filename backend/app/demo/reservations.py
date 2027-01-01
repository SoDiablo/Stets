"""Presentation data of the reservations: members, limits, a week of bookings. Owner: Hussam.

One step of `python -m app.demo`. As in the other steps, every row is made by the service functions.
Bookings in the past are refused, so the past ones are made with the clock set back to their day.
"""

from dataclasses import dataclass
from datetime import UTC, time, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import RoleName, User
from app.core.time import frozen_time, today_local, utc_now
from app.modules.access import jobs as access_jobs
from app.modules.access import service as access_service
from app.modules.access.models import AccessMethod
from app.modules.assignments import service as assignments_service
from app.modules.assignments.schemas import AssignmentReturnCreate
from app.modules.facilities.facilities.models import Facility
from app.modules.inventory import service as inventory_service
from app.modules.inventory.models import Category, Equipment
from app.modules.inventory.schemas import EquipmentCreate
from app.modules.reservations import equipment as equipment_service
from app.modules.reservations import service as reservations_service
from app.modules.reservations.models import Reservation, ReservationEquipmentRequest
from app.modules.reservations.schemas import EquipmentItem, EquipmentLimitIn, ReservationCreate
from app.modules.reservations.slots import local_to_utc
from app.modules.users import service as users_service
from app.modules.users.schemas import MemberCreate
from app.seed import DEMO_USERS

# Fictional (D-23). They get the demo password of the staff accounts.
MEMBERS: tuple[tuple[str, str, str], ...] = (
    ("Burak Tan", "uye@stets.local", "0532 000 00 21"),
    ("Selin Ateş", "uye2@stets.local", "0532 000 00 22"),
    ("Onur Yıldız", "uye3@stets.local", "0532 000 00 23"),
)
BURAK, SELIN, ONUR = (email for _, email, _ in MEMBERS)

RACKET, RACKET_STOCK = "Tenis Raketi", 5

LIMITS: tuple[tuple[str, str, int], ...] = (
    ("TENIS", RACKET, 2),
    ("HALI_SAHA", "Futbol Topu", 2),
    ("BASKETBOL", "Basketbol Topu", 1),
)


@dataclass(frozen=True)
class Booking:
    member: str
    area: str
    day: int  # days from today
    hour: int  # local time
    item: str | None = None  # always 2 pieces
    note: str | None = None
    came: bool = False  # entry, exit and return of the equipment


BOOKINGS: tuple[Booking, ...] = (
    Booking(BURAK, "Tenis Kortu", -3, 18, RACKET, came=True),
    Booking(SELIN, "Tenis Kortu", -2, 19),  # GELMEDI
    Booking(ONUR, "Tenis Kortu", -1, 10, came=True),
    Booking(SELIN, "Ana Saha", -1, 20),
    Booking(BURAK, "Spor Salonu", 0, 20),
    Booking(SELIN, "Yan Saha", 0, 21, "Futbol Topu"),
    Booking(SELIN, "Tenis Kortu", 1, 18, RACKET),
    Booking(BURAK, "Tenis Kortu", 2, 11),
    Booking(ONUR, "Tenis Kortu", 2, 18, RACKET),
    # One racket is left by now: waits for Depo (BEKLIYOR).
    Booking(ONUR, "Tenis Kortu", 3, 18, RACKET, note="İki kişiyiz, mümkünse 2 raket rica ederiz."),
)


def _user(session: Session, email: str) -> User | None:
    return session.scalars(select(User).where(User.email == email)).first()


def _staff(session: Session, role: RoleName) -> User:
    return _user(session, next(email for _, email, r, _ in DEMO_USERS if r == role))


def _equipment_id(session: Session, name: str) -> int:
    return session.scalars(select(Equipment.equipment_id).where(Equipment.name == name)).one()


def load(session: Session, demo_password: str) -> None:
    with frozen_time(local_to_utc(today_local() - timedelta(days=7), time(9))):
        _members_and_equipment(session, demo_password)
    # shortcut: all bookings or none, because their days move with the loading day; after a run
    # that failed half-way, load into a clean database.
    member_ids = select(User.user_id).where(User.email.in_(email for _, email, _ in MEMBERS))
    if session.scalars(
        select(Reservation.reservation_id).where(Reservation.member_user_id.in_(member_ids))
    ).first():
        return
    for booking in BOOKINGS:
        _book(session, booking)
    access_jobs.finish_reservations(session)


def _members_and_equipment(session: Session, demo_password: str) -> None:
    teknik = _staff(session, RoleName.TEKNIK_PERSONEL)
    depo = _staff(session, RoleName.DEPO_SORUMLUSU)
    for full_name, email, phone in MEMBERS:
        if _user(session, email) is None:
            users_service.create_member(
                session,
                teknik,
                MemberCreate(full_name=full_name, email=email, phone=phone, password=demo_password),
            )
    if not session.scalars(select(Equipment).where(Equipment.name == RACKET)).first():
        category_id = session.scalars(
            select(Category.category_id).where(Category.category_name == "Antrenman Malzemesi")
        ).one()
        inventory_service.create_equipment(
            session,
            depo,
            EquipmentCreate(
                name=RACKET,
                category_id=category_id,
                track_type="SAYIMLI",
                unit="adet",
                min_stock=0,
                initial_qty=RACKET_STOCK,
            ),
        )
    existing = {(x.area_type, x.equipment_id) for x in equipment_service.list_limits(session)}
    for area_type, product, max_qty in LIMITS:
        equipment_id = _equipment_id(session, product)
        if (area_type, equipment_id) not in existing:  # a limit changed by hand stays
            equipment_service.set_limit(
                session,
                depo,
                EquipmentLimitIn(area_type=area_type, equipment_id=equipment_id, max_qty=max_qty),
            )


def _book(session: Session, booking: Booking) -> None:
    member = _user(session, booking.member)
    area_id = session.scalars(
        select(Facility.facility_id).where(Facility.name == booking.area)
    ).one()
    starts_at = local_to_utc(today_local() + timedelta(days=booking.day), time(booking.hour))
    items = []
    if booking.item:
        items = [EquipmentItem(equipment_id=_equipment_id(session, booking.item), quantity=2)]
    with frozen_time(min(utc_now(), starts_at - timedelta(days=1))):
        created = reservations_service.create_reservation(
            session,
            member,
            ReservationCreate(
                facility_id=area_id,
                starts_at=starts_at.replace(tzinfo=UTC),
                equipment=items,
                equipment_note=booking.note,
            ),
        )
    if not booking.came:
        return
    with frozen_time(starts_at - timedelta(minutes=10)):
        access_service.check_in(session, member.user_id, area_id, AccessMethod.QR_OKUT)
        session.commit()
    with frozen_time(starts_at + timedelta(minutes=55)):
        access_service.check_out(session, member.user_id, area_id, AccessMethod.QR_OKUT)
        session.commit()
        for assignment_id in session.scalars(
            select(ReservationEquipmentRequest.assignment_id).where(
                ReservationEquipmentRequest.reservation_id == created.reservation_id
            )
        ).all():
            assignments_service.create_return(
                session,
                _staff(session, RoleName.DEPO_SORUMLUSU),
                assignment_id,
                AssignmentReturnCreate(quantity=2, return_condition="SAGLAM", note="Demo verisi"),
            )
