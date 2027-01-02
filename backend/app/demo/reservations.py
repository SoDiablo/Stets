"""Presentation data of the reservations: members, limits, a week of bookings. Owner: Hussam.

One step of `python -m app.demo`. As in the other steps, every row is made by the service functions.
Bookings in the past are refused, so all are made with the clock set back to before the first one.
"""

from dataclasses import dataclass
from datetime import UTC, date, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.models import RoleName, User
from app.core.privacy import NOTICE_VERSION
from app.core.time import frozen_time, to_local, today_local, utc_now
from app.demo import subscriptions as subscriptions_part
from app.modules.access import jobs as access_jobs
from app.modules.access import service as access_service
from app.modules.access.models import AccessMethod
from app.modules.assignments import jobs as assignments_jobs
from app.modules.assignments import service as assignments_service
from app.modules.assignments.schemas import AssignmentReturnCreate
from app.modules.facilities.facilities.models import Facility
from app.modules.inventory import service as inventory_service
from app.modules.inventory.models import Category, Equipment
from app.modules.inventory.schemas import EquipmentCreate
from app.modules.reservations import equipment as equipment_service
from app.modules.reservations import fixed_slots, postponement
from app.modules.reservations import service as reservations_service
from app.modules.reservations.models import Reservation, ReservationEquipmentRequest
from app.modules.reservations.schemas import EquipmentItem, EquipmentLimitIn, ReservationCreate
from app.modules.reservations.slots import local_to_utc
from app.modules.subscriptions.models import PaymentMethod
from app.modules.subscriptions.payments import service as payments
from app.modules.subscriptions.payments.schemas import PaymentCreate
from app.modules.subscriptions.periods import month_end
from app.modules.subscriptions.plans import service as plans
from app.modules.subscriptions.renewals import service as renewals
from app.modules.subscriptions.schemas import FixedSubscriptionCreate
from app.modules.users import service as users_service
from app.modules.users.schemas import MemberCreate
from app.seed import DEMO_USERS

# Fictional (D-23). They get the demo password of the staff accounts.
MEMBERS: tuple[tuple[str, str, str], ...] = (
    ("Burak Tan", "uye@stets.local", "0532 000 00 21"),
    ("Selin Ateş", "uye2@stets.local", "0532 000 00 22"),
    ("Onur Yıldız", "uye3@stets.local", "0532 000 00 23"),
    # No bookings, only a subscription with a discount or a special price (subscriptions.py).
    ("Derya Koç", "uye4@stets.local", "0532 000 00 24"),
    ("Emre Şahin", "uye5@stets.local", "0532 000 00 25"),
    # A fixed hour every week, already renewed for the next month (_fixed_hour).
    ("Kerem Doğan", "uye6@stets.local", "0532 000 00 26"),
)
BURAK, SELIN, ONUR, _, _, KEREM = (email for _, email, _ in MEMBERS)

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
    came: bool = False  # entry and exit
    kept: bool = False  # the equipment of this past booking never came back


BOOKINGS: tuple[Booking, ...] = (
    Booking(BURAK, "Tenis Kortu", -3, 18, RACKET, came=True),
    Booking(SELIN, "Tenis Kortu", -2, 19),  # GELMEDI
    # The only overdue zimmet of a member (#134 scenario 7): BR-09 blocks Onur.
    Booking(ONUR, "Tenis Kortu", -1, 10, RACKET, came=True, kept=True),
    Booking(SELIN, "Ana Saha", -1, 20, "Futbol Topu"),
    Booking(BURAK, "Spor Salonu", 0, 20),
    Booking(SELIN, "Yan Saha", 0, 21),
    Booking(SELIN, "Tenis Kortu", 1, 18),
    Booking(BURAK, "Tenis Kortu", 2, 11),
    # Open equipment only with Onur, so the others are not blocked on the days after the base day.
    Booking(ONUR, "Tenis Kortu", 3, 18, RACKET),
    # One racket is left by now: waits for Depo (BEKLIYOR).
    Booking(SELIN, "Tenis Kortu", 3, 19, RACKET, note="İki kişiyiz, mümkünse 2 raket rica ederiz."),
    # Inside CLOSURE: postponed, with a make-up hour and the free Ana Saha in the notification.
    Booking(BURAK, "Yan Saha", 4, 18),
    Booking(ONUR, "Yan Saha", 4, 20),
)

# (area, days from today, from hour, to hour, reason)
CLOSURE = ("Yan Saha", 4, 17, 22, "Aydınlatma direklerinin bakımı yapılacak.")

FIXED_AREA, FIXED_HOUR, FIXED_PLAN = "Voleybol Sahası", 19, "Sabit Saat (haftalık)"
FIXED_STARTS, FIXED_RENEWED = -28, -2  # days from today: 3 or 4 days before the end


def _user(session: Session, email: str) -> User | None:
    return session.scalars(select(User).where(User.email == email)).first()


def _staff(session: Session, role: RoleName) -> User:
    return _user(session, next(email for _, email, r, _ in DEMO_USERS if r == role))


def _equipment_id(session: Session, name: str) -> int:
    return session.scalars(select(Equipment.equipment_id).where(Equipment.name == name)).one()


def loaded_base_date(session: Session) -> date | None:
    """The base day of the bookings in this database: nobody can book before the first one."""
    first = session.scalar(
        select(func.min(Reservation.starts_at))
        .join(User, User.user_id == Reservation.member_user_id)
        .where(User.email.in_({booking.member for booking in BOOKINGS}))
    )
    return first and to_local(first).date() - timedelta(days=min(b.day for b in BOOKINGS))


def load(session: Session, demo_password: str) -> None:
    with frozen_time(local_to_utc(today_local() - timedelta(days=30), time(9))):
        _members_and_equipment(session, demo_password)
    subscriptions_part.load(session)
    subscriptions_part.warnings(session)
    # shortcut: all bookings or none, because their days move with the loading day; after a run
    # that failed half-way, load into a clean database.
    if loaded_base_date(session):
        return
    for booking in BOOKINGS:
        _book(session, booking)
    _fixed_hour(session)
    _close(session)
    access_jobs.finish_reservations(session)
    assignments_jobs.mark_overdue(session)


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
            # Derya and Emre have not read the Aydınlatma Metni, to show the first login (#178).
            if email in (BURAK, SELIN, ONUR, KEREM):
                users_service.confirm_privacy_notice(session, _user(session, email), NOTICE_VERSION)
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


def _area_id(session: Session, name: str) -> int:
    return session.scalars(select(Facility.facility_id).where(Facility.name == name)).one()


def _fixed_hour(session: Session) -> None:
    """Kerem's Sabit Saat: paid, its weeks booked at once, then renewed (not paid yet)."""
    teknik = _staff(session, RoleName.TEKNIK_PERSONEL)
    today = today_local()
    starts_on = today + timedelta(days=FIXED_STARTS)
    plan = next(plan for plan in plans.list_plans(session) if plan.name == FIXED_PLAN)
    with frozen_time(local_to_utc(starts_on, time(9))):
        subscription_id, _ = fixed_slots.create_fixed_subscription(
            session,
            teknik,
            FixedSubscriptionCreate(
                member_user_id=_user(session, KEREM).user_id,
                facility_id=_area_id(session, FIXED_AREA),
                starts_on=starts_on,
                ends_on=month_end(starts_on),
                fixed_weekday=starts_on.weekday(),
                fixed_start_time=time(FIXED_HOUR),
                plan_id=plan.plan_id,
            ),
        )
        payments.record_payment(
            session,
            teknik,
            subscription_id,
            PaymentCreate(amount=plan.price, method=PaymentMethod.HAVALE),
        )
    with frozen_time(local_to_utc(today + timedelta(days=FIXED_RENEWED), time(12))):
        renewals.request_renewal(session, _user(session, KEREM), subscription_id)


def _close(session: Session) -> None:
    area, day, from_hour, to_hour, reason = CLOSURE
    on = today_local() + timedelta(days=day)
    postponement.close_area(
        session,
        _staff(session, RoleName.TEKNIK_PERSONEL),
        _area_id(session, area),
        local_to_utc(on, time(from_hour)).replace(tzinfo=UTC),
        local_to_utc(on, time(to_hour)).replace(tzinfo=UTC),
        reason,
    )


def _book(session: Session, booking: Booking) -> None:
    member = _user(session, booking.member)
    area_id = _area_id(session, booking.area)
    starts_at = local_to_utc(today_local() + timedelta(days=booking.day), time(booking.hour))
    items = []
    if booking.item:
        items = [EquipmentItem(equipment_id=_equipment_id(session, booking.item), quantity=2)]
    # Selin books once the package has started (subscriptions.py), one day after the others.
    with frozen_time(utc_now() - timedelta(days=3 if booking.member == SELIN else 4)):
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
    if booking.came:
        with frozen_time(starts_at - timedelta(minutes=10)):
            access_service.check_in(session, member.user_id, area_id, AccessMethod.QR_OKUT)
            session.commit()
        with frozen_time(starts_at + timedelta(minutes=55)):
            access_service.check_out(session, member.user_id, area_id, AccessMethod.QR_OKUT)
            session.commit()
    if booking.day >= 0 or booking.kept:
        return
    with frozen_time(starts_at + timedelta(minutes=55)):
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
