"""Payments of subscriptions (P3-L2, #126; amounts and corrections: #175). Owner: Lina, Kusai.

No online payment (30.12.2026 meeting): the member pays at the desk, in cash or otherwise, and
Yönetici or Teknik Personel records it. A subscription starts ODEME_BEKLENIYOR (database default);
marking it paid sets ODENDI, `paid_at` and `paid_marked_by` and writes SUBSCRIPTION_PAYMENT_MARKED
in the same transaction. That is for a subscription without a price.

With a price (#175) every payment is an insert-only row. `payment_status` is their summary: ODENDI
once the total reaches the price. It is set in the same transaction, under the member lock and then
the subscription lock (the order of subscriptions/jobs.py), so two payments at the same moment
cannot exceed the price. Nothing is edited or deleted: a correction is a negative row.

Other modules read the status through `subscriptions.service.get_payment_status`.
"""

import enum
from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import ColumnElement, and_, select
from sqlalchemy.orm import Session

from app.core import audit
from app.core.audit import AuditAction
from app.core.errors import ConflictError, NotFoundError, ValidationFailedError
from app.core.models import User
from app.core.money import format_money
from app.core.pagination import Page, PageParams, paginate
from app.core.time import local_timezone, to_local, today_local, utc_now
from app.modules.notifications import service as notifications
from app.modules.subscriptions import repository
from app.modules.subscriptions.models import (
    PaymentMethod,
    PaymentStatus,
    Subscription,
    SubscriptionPayment,
    SubscriptionStatus,
)
from app.modules.subscriptions.payments.schemas import (
    CorrectionCreate,
    PaymentCreate,
    PaymentOverviewOut,
    PaymentSummaryOut,
)
from app.modules.subscriptions.pricing import (
    PAYMENT_LATE_AFTER_DAYS,
    PaymentState,
    payment_state,
)

SUBSCRIPTION_NOT_FOUND = "Abonelik bulunamadı."
ALREADY_PAID = "Bu aboneliğin ödemesi zaten alınmış."
HAS_PRICE = "Bu aboneliğin fiyatı var; ödemeyi tutarıyla kaydedin."
NO_PRICE = "Bu aboneliğin fiyatı yok. Önce fiyat girin veya ödendi olarak işaretleyin."
TOO_MUCH = "Ödeme kalan tutardan fazla olamaz. Kalan: {remaining}."
DATE_RANGE = "Başlangıç tarihi bitiş tarihinden sonra olamaz."
FUTURE = "Ödeme tarihi gelecekte olamaz."
PAYMENT_NOT_FOUND = "Ödeme bulunamadı."
IS_CORRECTION = "Bir düzeltme kaydı düzeltilemez; asıl ödemeyi düzeltin."
NOT_LESS = "Doğru tutar {net} tutarından az olmalıdır. Eksik kalan kısmı yeni ödeme olarak ekleyin."

METHOD_LABELS = {
    PaymentMethod.NAKIT: "Nakit",
    PaymentMethod.KART: "Kart",
    PaymentMethod.HAVALE: "Havale",
}


def get_payment_status(session: Session, subscription_id: int) -> PaymentStatus:
    """Payment state of one subscription. Read-only; an unknown id raises NotFoundError."""
    status = session.scalar(
        select(Subscription.payment_status).where(Subscription.subscription_id == subscription_id)
    )
    if status is None:
        raise NotFoundError(SUBSCRIPTION_NOT_FOUND)
    return status


def add_payment(session: Session, actor: User, subscription_id: int) -> Subscription:
    """Mark the subscription paid inside the caller's transaction (no commit).

    The subscription row is locked first (only that row: the model has no joined relations), so
    two confirmations at the same moment run one after the other and the second one gets 409
    instead of overwriting `paid_at` and `paid_marked_by`.
    """
    subscription = session.get(
        Subscription, subscription_id, with_for_update=True, populate_existing=True
    )
    if subscription is None:
        raise NotFoundError(SUBSCRIPTION_NOT_FOUND)
    if subscription.payment_status == PaymentStatus.ODENDI:
        raise ConflictError(ALREADY_PAID)
    if subscription.price is not None:
        raise ConflictError(HAS_PRICE)
    subscription.payment_status = PaymentStatus.ODENDI
    subscription.paid_at = utc_now()
    subscription.paid_marked_by = actor.user_id
    session.flush()
    member = session.get(User, subscription.member_user_id)
    audit.log(
        session,
        actor.user_id,
        AuditAction.SUBSCRIPTION_PAYMENT_MARKED,
        "subscription",
        subscription.subscription_id,
        details={
            "old": PaymentStatus.ODEME_BEKLENIYOR,
            "new": PaymentStatus.ODENDI,
            "member": member.full_name if member else None,
        },
    )
    return subscription


def mark_paid(session: Session, actor: User, subscription_id: int) -> Subscription:
    """`add_payment` in its own transaction (one commit): the status and its audit row are saved
    together. On any error nothing is committed; the request's session is closed and the database
    rolls everything back."""
    subscription = add_payment(session, actor, subscription_id)
    session.commit()
    return subscription


# --- Payments with an amount (#175) ---------------------------------------------------------------


def lock_subscription(session: Session, subscription_id: int) -> Subscription:
    """The subscription row FOR UPDATE, after its member's row (LOCKING CONTRACT)."""
    member_user_id = session.scalar(
        select(Subscription.member_user_id).where(Subscription.subscription_id == subscription_id)
    )
    if member_user_id is None:
        raise NotFoundError(SUBSCRIPTION_NOT_FOUND)
    repository.get_user(session, member_user_id, for_update=True)
    return repository.get_subscription(session, subscription_id, for_update=True)


def paid_total(session: Session, subscription_id: int) -> Decimal:
    """Under the lock: a locking read, so it includes what was committed while waiting."""
    rows = repository.payments_of(session, [subscription_id], locking=True)
    return sum((row.amount for row in rows), Decimal("0.00"))


def sync_status(
    subscription: Subscription, paid: Decimal, actor: User, paid_at: datetime | None = None
) -> None:
    """`payment_status` = is the price covered? Called after every change of price or payments."""
    if paid >= subscription.price:
        if subscription.payment_status != PaymentStatus.ODENDI:
            subscription.payment_status = PaymentStatus.ODENDI
            subscription.paid_at = paid_at or utc_now()
            subscription.paid_marked_by = actor.user_id
    else:
        subscription.payment_status = PaymentStatus.ODEME_BEKLENIYOR
        subscription.paid_at = subscription.paid_marked_by = None


def record_payment(
    session: Session, actor: User, subscription_id: int, data: PaymentCreate
) -> SubscriptionPayment:
    """Money received at the desk: one row, the summary, the audit entry and the member's
    notification in one transaction."""
    now = utc_now()
    paid_at = now if data.paid_at is None else data.paid_at.astimezone(UTC).replace(tzinfo=None)
    if paid_at > now + timedelta(minutes=1):  # the clocks of two computers may differ a little
        raise ValidationFailedError({"paid_at": FUTURE})
    subscription = lock_subscription(session, subscription_id)
    if subscription.payment_status == PaymentStatus.ODENDI:
        raise ConflictError(ALREADY_PAID)
    if subscription.price is None:
        raise ConflictError(NO_PRICE)
    paid = paid_total(session, subscription_id)
    remaining = subscription.price - paid
    if data.amount > remaining:
        raise ConflictError(TOO_MUCH.format(remaining=format_money(remaining)))
    payment = repository.add_row(
        session,
        SubscriptionPayment(
            subscription_id=subscription_id,
            amount=data.amount,
            method=data.method,
            note=data.note,
            paid_at=paid_at,
            recorded_by=actor.user_id,
            created_at=now,
        ),
    )
    sync_status(subscription, paid + data.amount, actor, paid_at)
    remaining -= data.amount
    audit.log(
        session,
        actor.user_id,
        AuditAction.SUBSCRIPTION_PAYMENT_RECORDED,
        "subscription",
        subscription_id,
        details={
            "member": _member_name(session, subscription),
            "payment_id": payment.payment_id,
            "amount": data.amount,
            "method": data.method,
            "remaining": remaining,
            "payment_status": subscription.payment_status,
        },
    )
    rest = f" Kalan: {format_money(remaining)}." if remaining else " Borcunuz kalmadı."
    notifications.notify_user(
        session,
        subscription.member_user_id,
        "Ödemeniz alındı",
        f"Ödemeniz alındı: {format_money(data.amount)} ({METHOD_LABELS[data.method]}).{rest}",
        entity_type="subscription",
        entity_id=subscription_id,
    )
    session.commit()
    return payment


def correct_payment(
    session: Session, actor: User, subscription_id: int, payment_id: int, data: CorrectionCreate
) -> SubscriptionPayment:
    """Bring a payment down to the amount that was really received (0 = it never happened) with a
    negative row. It carries the date of the payment, so the daily totals become right."""
    subscription = lock_subscription(session, subscription_id)
    rows = repository.payments_of(session, [subscription_id], locking=True)
    original = next((row for row in rows if row.payment_id == payment_id), None)
    if original is None:
        raise NotFoundError(PAYMENT_NOT_FOUND)
    if original.correction_of is not None:
        raise ConflictError(IS_CORRECTION)
    net = net_amounts(rows)[payment_id]
    if data.correct_amount >= net:
        raise ValidationFailedError({"correct_amount": NOT_LESS.format(net=format_money(net))})
    correction = repository.add_row(
        session,
        SubscriptionPayment(
            subscription_id=subscription_id,
            amount=data.correct_amount - net,
            method=original.method,
            note=data.reason,
            paid_at=original.paid_at,
            recorded_by=actor.user_id,
            created_at=utc_now(),
            correction_of=payment_id,
        ),
    )
    paid = sum((row.amount for row in rows), correction.amount)
    sync_status(subscription, paid, actor)
    audit.log(
        session,
        actor.user_id,
        AuditAction.SUBSCRIPTION_PAYMENT_CORRECTED,
        "subscription",
        subscription_id,
        details={
            "member": _member_name(session, subscription),
            "payment_id": payment_id,
            "old": net,
            "new": data.correct_amount,
            "reason": data.reason,
            "payment_status": subscription.payment_status,
        },
    )
    session.commit()
    return correction


def net_amounts(rows: Collection[SubscriptionPayment]) -> dict[int, Decimal]:
    """What is left of each payment after its corrections."""
    net: dict[int, Decimal] = {}
    for row in rows:
        key = row.correction_of or row.payment_id
        net[key] = net.get(key, Decimal("0.00")) + row.amount
    return net


def _member_name(session: Session, subscription: Subscription) -> str | None:
    member = repository.get_user(session, subscription.member_user_id)
    return member.full_name if member else None


def money_out(item: Subscription, plan_name: str | None, paid: Decimal | None, today: date) -> dict:
    """The fields of `SubscriptionMoney`."""
    paid = paid or Decimal("0.00")
    return {
        "plan_id": item.plan_id,
        "plan_name": plan_name,
        "list_price": item.list_price,
        "discount_percent": item.discount_percent,
        "custom_price": item.custom_price,
        "price": item.price,
        "paid_total": paid,
        "remaining_amount": None if item.price is None else max(item.price - paid, Decimal("0.00")),
        "payment_state": payment_state(item.payment_status, paid, item.starts_on, today),
    }


# --- Ödemeler page (#175) -------------------------------------------------------------------------


class PaymentFilter(enum.StrEnum):
    """A payment state, or ODENMEDI: every open subscription that is not fully paid (the number on
    the dashboard card)."""

    ODENDI = "ODENDI"
    KISMI = "KISMI"
    ODEME_BEKLENIYOR = "ODEME_BEKLENIYOR"
    GECIKTI = "GECIKTI"
    ODENMEDI = "ODENMEDI"


@dataclass(frozen=True)
class PaymentFilters:
    q: str | None = None
    state: PaymentFilter | None = None
    plan_id: int | None = None
    starts_from: date | None = None  # starts_on on or after this day
    starts_to: date | None = None


def _late_before(today: date) -> date:
    return today - timedelta(days=PAYMENT_LATE_AFTER_DAYS)


def _is_late(today: date) -> ColumnElement[bool]:
    """Money is still owed after the last payment day, also for a closed subscription. The one rule
    of the "Geciken" cards and of the list they open."""
    return and_(
        Subscription.payment_status == PaymentStatus.ODEME_BEKLENIYOR,
        Subscription.starts_on < _late_before(today),
    )


def payment_overview(
    session: Session, params: PageParams, filters: PaymentFilters
) -> Page[PaymentOverviewOut]:
    """One row per subscription, the longest overdue first. Read only."""
    if filters.starts_from and filters.starts_to and filters.starts_from > filters.starts_to:
        raise ValidationFailedError({"starts_from": DATE_RANGE})
    today = today_local()
    late_before = _late_before(today)
    statement = repository.payment_overview_query(late_before)
    if term := (filters.q or "").strip():
        statement = statement.where(repository.member_search(term))
    if filters.plan_id is not None:
        statement = statement.where(Subscription.plan_id == filters.plan_id)
    if filters.starts_from is not None:
        statement = statement.where(Subscription.starts_on >= filters.starts_from)
    if filters.starts_to is not None:
        statement = statement.where(Subscription.starts_on <= filters.starts_to)
    unpaid = Subscription.payment_status == PaymentStatus.ODEME_BEKLENIYOR
    conditions = {
        None: (),
        PaymentFilter.ODENDI: (~unpaid,),
        PaymentFilter.ODENMEDI: (unpaid, Subscription.status == SubscriptionStatus.AKTIF),
        PaymentFilter.GECIKTI: (_is_late(today),),
        PaymentFilter.KISMI: (
            unpaid,
            Subscription.starts_on >= late_before,
            repository.PAID > 0,
        ),
        PaymentFilter.ODEME_BEKLENIYOR: (
            unpaid,
            Subscription.starts_on >= late_before,
            repository.PAID == 0,
        ),
    }
    page = paginate(session, statement.where(*conditions[filters.state]), params)
    last = {
        row.subscription_id: row
        for row in repository.payments_of(
            session, [item.subscription_id for item, *_ in page.items]
        )
        if row.correction_of is None
    }
    return Page[PaymentOverviewOut](
        items=[
            _overview_row(item, name, phone, email, plan, paid, last, today)
            for item, name, phone, email, plan, paid, _rank in page.items
        ],
        total=page.total,
        page=page.page,
        page_size=page.page_size,
    )


def _overview_row(
    item: Subscription,
    member_name: str,
    phone: str | None,
    email: str,
    plan_name: str | None,
    paid: Decimal,
    last: dict[int, SubscriptionPayment],
    today: date,
) -> PaymentOverviewOut:
    money = money_out(item, plan_name, paid, today)
    late = money["payment_state"] == PaymentState.GECIKTI
    payment = last.get(item.subscription_id)
    return PaymentOverviewOut(
        **money,
        subscription_id=item.subscription_id,
        member_user_id=item.member_user_id,
        member_name=member_name,
        member_phone=phone,
        member_email=email,
        subscription_type=item.subscription_type,
        starts_on=item.starts_on,
        ends_on=item.ends_on,
        status=item.status,
        days_since_start=(today - item.starts_on).days,
        days_late=(today - _last_payment_day(item)).days if late else None,
        last_paid_at=payment.paid_at if payment else item.paid_at,
        last_method=payment.method if payment else None,
    )


def _last_payment_day(item: Subscription) -> date:
    return item.starts_on + timedelta(days=PAYMENT_LATE_AFTER_DAYS)


def payment_summary(session: Session) -> PaymentSummaryOut:
    """The cards of the Ödemeler page; days and months are Europe/Istanbul. The debt counts open
    subscriptions only; `late_count` counts closed ones that still owe money too (`_is_late`)."""
    today = today_local()
    month = today.replace(day=1)
    next_month = (month + timedelta(days=32)).replace(day=1)
    return PaymentSummaryOut(
        collected_today=repository.collected(
            session, _day_start(today), _day_start(today + timedelta(days=1))
        ),
        collected_month=repository.collected(session, _day_start(month), _day_start(next_month)),
        outstanding_total=repository.open_debt(session),
        late_count=repository.count_subscriptions(session, _is_late(today)),
    )


@dataclass
class MonthlyCollection:
    """One month of the Tahsilat report (#182), Europe/Istanbul."""

    month: date  # its first day
    methods: dict[PaymentMethod, Decimal]
    outstanding: Decimal = Decimal("0.00")  # still owed for the open periods that began in it

    @property
    def collected(self) -> Decimal:
        return sum(self.methods.values(), Decimal("0.00"))


def monthly_collections(session: Session) -> list[MonthlyCollection]:
    """Every month with money in it, newest first. The same rules as `payment_summary`: a
    correction counts in the month of its payment, a closed subscription owes nothing."""
    months: dict[date, MonthlyCollection] = {}

    def month_of(day: date) -> MonthlyCollection:
        first = day.replace(day=1)
        empty = {method: Decimal("0.00") for method in PaymentMethod}
        return months.setdefault(first, MonthlyCollection(first, empty))

    # shortcut: adds up every payment in Python, group in SQL when there are 100.000 of them
    for paid_at, method, amount in repository.all_payments(session):
        month_of(to_local(paid_at).date()).methods[method] += amount
    for starts_on, owed in repository.open_debt_by_start(session):
        month_of(starts_on).outstanding += owed
    return sorted(months.values(), key=lambda row: row.month, reverse=True)


def _day_start(day: date) -> datetime:
    return datetime.combine(day, time(), local_timezone()).astimezone(UTC).replace(tzinfo=None)
