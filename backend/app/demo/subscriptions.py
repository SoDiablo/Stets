"""Presentation data of the subscriptions: a campaign, prices, payments, notes (#175). Owner: Kusai.

Called by the reservation step of `python -m app.demo`, before the bookings, so that they use the
hours of a package. The default plans come from migration 0006. Every row is made by the service
functions with the clock set to its day; a member who already has a subscription is skipped.
"""

from dataclasses import dataclass
from datetime import date, time, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import RoleName, User
from app.core.time import frozen_time, today_local, utc_now
from app.modules.reservations.slots import local_to_utc
from app.modules.subscriptions import jobs, service
from app.modules.subscriptions.management import service as management
from app.modules.subscriptions.models import PaymentMethod, Subscription, SubscriptionType
from app.modules.subscriptions.payments import service as payments
from app.modules.subscriptions.payments.schemas import PaymentCreate
from app.modules.subscriptions.periods import month_end
from app.modules.subscriptions.plans import service as plans
from app.modules.subscriptions.plans.schemas import PlanCreate
from app.modules.subscriptions.schemas import SubscriptionCreate
from app.seed import DEMO_USERS

CAMPAIGN = "Yeni Yıl Kampanyası"
CAMPAIGN_ENDS = date(2027, 1, 31)


@dataclass(frozen=True)
class Deal:
    """One subscription; the days count from today."""

    member: str
    plan: str
    day: int
    price: dict[str, Decimal | str]  # discount, special price, price of the next period
    payments: tuple[tuple[int, int, PaymentMethod], ...] = ()  # (day, amount, method)
    notes: tuple[tuple[int, str], ...] = ()
    length: int = 0  # days, for a plan with chosen dates


DEALS: tuple[Deal, ...] = (
    # Ends in a few days: the renewal reminder is sent and "Yenile" is open, at a lower price.
    Deal(
        "uye@stets.local",
        "Sınırsız Aylık",
        -27,
        {"renewal_discount_percent": Decimal(15), "price_reason": "Düzenli üye"},
        ((-27, 500, PaymentMethod.NAKIT), (-20, 500, PaymentMethod.KART)),
        ((-6, "Yenilemede %15 indirim sözü verildi."),),
    ),
    # Starts when the member books (reservations.py): the bookings use hours of this package.
    Deal(
        "uye2@stets.local",
        "Paket 8 Saat",
        -3,
        {},
        ((-3, 300, PaymentMethod.NAKIT),),
        ((-2, "Kalan tutarı hafta sonu ödeyecek."),),
    ),
    Deal(
        "uye3@stets.local",
        "Sınırsız Aylık",
        -10,
        {},
        notes=((-5, "Telefonla arandı, ödeme için tesise gelecek."),),
    ),
    Deal(
        "uye4@stets.local",
        "Sınırsız Aylık",
        -1,
        {"discount_percent": Decimal(10), "price_reason": "Öğrenci indirimi"},
        ((-1, 400, PaymentMethod.HAVALE), (0, 500, PaymentMethod.KART)),
    ),
    Deal(
        "uye5@stets.local",
        "Sınırsız (tarih seçerek)",
        0,
        {"custom_price": Decimal(450), "price_reason": "Turnuva hazırlığı için anlaşıldı"},
        length=15,
    ),
)


def load(session: Session) -> None:
    staff = {
        role: session.scalars(select(User).where(User.email == email)).one()
        for _, email, role, _ in DEMO_USERS
    }
    today = today_local()
    _campaign(session, staff[RoleName.YONETICI], today)
    teknik = staff[RoleName.TEKNIK_PERSONEL]
    for deal in DEALS:
        _deal(session, teknik, deal, today)


def warnings(session: Session) -> None:
    """The daily jobs, so the reminder and the late payment are there right away."""
    jobs.notify_expiring(session)
    jobs.notify_late_payments(session)
    session.commit()


def _at(today: date, day: int):
    """09:00 of that day; now for today, because nothing may lie in the future."""
    return frozen_time(local_to_utc(today + timedelta(days=day), time(9)) if day < 0 else utc_now())


def _campaign(session: Session, actor: User, today: date) -> None:
    if any(plan.name == CAMPAIGN for plan in plans.list_plans(session)):
        return
    with _at(today, -7):
        plans.create_plan(
            session,
            actor,
            PlanCreate(
                name=CAMPAIGN,
                subscription_type="SINIRSIZ",
                duration_kind="AYLIK",
                price=Decimal(800),
                description="Ocak ayına özel: bir ay boyunca sınırsız randevu.",
                availability_kind="TARIH_ARALIGI",
                available_from=today - timedelta(days=7),
                available_until=max(CAMPAIGN_ENDS, today + timedelta(days=14)),
            ),
        )


def _deal(session: Session, actor: User, deal: Deal, today: date) -> None:
    member = session.scalars(select(User).where(User.email == deal.member)).one()
    if session.scalars(
        select(Subscription.subscription_id).where(Subscription.member_user_id == member.user_id)
    ).first():
        return
    plan = next(plan for plan in plans.list_plans(session) if plan.name == deal.plan)
    starts_on = today + timedelta(days=deal.day)
    with _at(today, deal.day):
        item = service.create_subscription(
            session,
            actor,
            SubscriptionCreate(
                member_user_id=member.user_id,
                subscription_type=plan.subscription_type.value,
                starts_on=starts_on,
                ends_on=(
                    starts_on + timedelta(days=deal.length - 1)
                    if deal.length
                    else month_end(starts_on)
                ),
                package_hours=(
                    plan.package_hours if plan.subscription_type == SubscriptionType.PAKET else None
                ),
                plan_id=plan.plan_id,
                **deal.price,
            ),
        )
    for day, amount, method in deal.payments:
        with _at(today, day):
            payments.record_payment(
                session,
                actor,
                item.subscription_id,
                PaymentCreate(amount=Decimal(amount), method=method),
            )
    for day, note in deal.notes:
        with _at(today, day):
            management.add_note(session, actor, item.subscription_id, note)
