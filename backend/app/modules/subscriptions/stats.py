"""Subscriptions — dashboard counts (P3-K5). Read-only; only the read layer calls them.

`None` = not built yet: the dashboard shows "Veri hazırlanıyor" instead of a made-up number. The
owner fills the function and changes its return type to `int`.
"""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.modules.subscriptions.models import PaymentStatus, Subscription, SubscriptionStatus


def count_payment_pending(session: Session) -> int:
    """Subscriptions that are not closed (status is not KAPANDI) and whose payment is
    ODEME_BEKLENIYOR. Those past `ends_on` but still in the grace period count too (P3-L2):
    there is deliberately no date filter. 0 when there are none."""
    return session.scalar(
        select(func.count())
        .select_from(Subscription)
        .where(
            Subscription.status != SubscriptionStatus.KAPANDI,
            Subscription.payment_status == PaymentStatus.ODEME_BEKLENIYOR,
        )
    )
