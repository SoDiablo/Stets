"""Editing a subscription after it was created (#175): price, notes, early closing. Owner: Kusai.

Each function is one transaction with its audit entry, under the member lock and then the
subscription lock (LOCKING CONTRACT in subscriptions/jobs.py).
"""

from decimal import Decimal

from sqlalchemy.orm import Session

from app.core import audit
from app.core.audit import AuditAction
from app.core.errors import ConflictError, NotFoundError, ValidationFailedError
from app.core.models import User
from app.core.money import format_money
from app.core.time import utc_now
from app.modules.subscriptions import jobs, repository
from app.modules.subscriptions.management.schemas import PriceUpdate
from app.modules.subscriptions.models import (
    PaymentStatus,
    Subscription,
    SubscriptionNote,
    SubscriptionStatus,
)
from app.modules.subscriptions.payments import service as payments
from app.modules.subscriptions.pricing import final_price

CURRENT = ("discount_percent", "custom_price")
RENEWAL = ("renewal_discount_percent", "renewal_price")
NO_LIST_PRICE = "Bu aboneliğin plan fiyatı yok; indirim yerine özel fiyat girin."
ALREADY_PAID_WITHOUT_PRICE = "Ödendi işaretli eski aboneliğe fiyat girilemez."
BELOW_PAID = "Yeni fiyat alınan ödemeden ({paid}) az olamaz. Önce ödemeyi düzeltin."
RENEWAL_DONE = "Yeni dönem zaten açıldı; fiyatını yeni abonelikten düzenleyin."
CLOSED = "Bu abonelik zaten kapanmış."


def update_price(session: Session, actor: User, subscription_id: int, data: PriceUpdate) -> None:
    """Another discount or price for this period or for the next one. The list price stays what it
    was when the subscription was created."""
    item = payments.lock_subscription(session, subscription_id)
    sent = data.model_fields_set
    changes: dict[str, dict] = {}

    def change(names: tuple[str, ...]) -> bool:
        before = len(changes)
        for name in names:
            old, new = getattr(item, name), getattr(data, name)
            if old != new:
                changes[name] = {"old": old, "new": new}
                setattr(item, name, new)
        return len(changes) > before

    if sent.intersection(RENEWAL) and change(RENEWAL):
        if item.status == SubscriptionStatus.KAPANDI:
            raise ConflictError(CLOSED)
        if item.renewal_requested_at or repository.renewal_of(session, subscription_id):
            raise ConflictError(RENEWAL_DONE)
        if item.list_price is None and data.renewal_discount_percent is not None:
            raise ValidationFailedError({"renewal_discount_percent": NO_LIST_PRICE})
    if sent.intersection(CURRENT) and change(CURRENT):
        _reprice(session, actor, item, changes)
    if not changes:
        return
    audit.log(
        session,
        actor.user_id,
        AuditAction.SUBSCRIPTION_PRICE_CHANGED,
        "subscription",
        subscription_id,
        details={"changes": changes, "reason": data.price_reason},
    )
    session.commit()


def _reprice(session: Session, actor: User, item: Subscription, changes: dict) -> None:
    if item.list_price is None:
        if item.discount_percent is not None or item.custom_price is None:
            raise ValidationFailedError({"custom_price": NO_LIST_PRICE})
        if item.price is None and item.payment_status == PaymentStatus.ODENDI:
            raise ConflictError(ALREADY_PAID_WITHOUT_PRICE)
    price = final_price(item.list_price or Decimal(0), item.discount_percent, item.custom_price)
    paid = payments.paid_total(session, item.subscription_id)
    if price < paid:
        raise ConflictError(BELOW_PAID.format(paid=format_money(paid)))
    if price != item.price:
        changes["price"] = {"old": item.price, "new": price}
        item.price = price
        payments.sync_status(item, paid, actor)


def add_note(session: Session, actor: User, subscription_id: int, text: str) -> None:
    if repository.get_subscription(session, subscription_id) is None:
        raise NotFoundError(payments.SUBSCRIPTION_NOT_FOUND)
    note = repository.add_row(
        session,
        SubscriptionNote(
            subscription_id=subscription_id,
            note=text,
            created_by=actor.user_id,
            created_at=utc_now(),
        ),
    )
    audit.log(
        session,
        actor.user_id,
        AuditAction.SUBSCRIPTION_NOTE_ADDED,
        "subscription",
        subscription_id,
        details={"note_id": note.note_id, "note": text},
    )
    session.commit()


def close_subscription(session: Session, actor: User, subscription_id: int, reason: str) -> None:
    """End a subscription before its time. A fixed-hour one releases its reservations that have
    not started, through the same handler as the daily job."""
    item = payments.lock_subscription(session, subscription_id)
    if item.status == SubscriptionStatus.KAPANDI:
        raise ConflictError(CLOSED)
    jobs.close(session, item, early_reason=reason, actor_user_id=actor.user_id)
    session.commit()


def close_all(session: Session, actor: User, member_user_id: int, reason: str) -> int:
    """#178: end every active subscription of a member. In the caller's transaction, which locked
    the member (no commit)."""
    items = repository.active_subscriptions(session, member_user_id, locking=True)
    for item in sorted(items, key=lambda row: row.subscription_id):
        jobs.close(session, item, early_reason=reason, actor_user_id=actor.user_id)
    return len(items)
