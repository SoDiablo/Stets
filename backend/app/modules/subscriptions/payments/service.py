"""Payment status of subscriptions (P3-L2, #126). Owner: Lina.

No online payment (30.12.2026 meeting): the member pays at the desk, in cash or otherwise, and
Yönetici or Teknik Personel records it. A subscription starts ODEME_BEKLENIYOR (database default);
marking it paid sets ODENDI, `paid_at` and `paid_marked_by` and writes SUBSCRIPTION_PAYMENT_MARKED
in the same transaction. There is no way back: reversing a payment is not in scope.

Other modules read the status through `subscriptions.service.get_payment_status`.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import audit
from app.core.audit import AuditAction
from app.core.errors import ConflictError, NotFoundError
from app.core.models import User
from app.core.time import utc_now
from app.modules.subscriptions.models import PaymentStatus, Subscription

SUBSCRIPTION_NOT_FOUND = "Abonelik bulunamadı."
ALREADY_PAID = "Bu aboneliğin ödemesi zaten alınmış."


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
