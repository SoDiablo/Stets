"""Subscriptions — dashboard counts (P3-K5). Read-only; only the read layer calls them.

`None` = not built yet: the dashboard shows "Veri hazırlanıyor" instead of a made-up number. The
owner fills the function and changes its return type to `int`.
"""

from sqlalchemy.orm import Session


def count_payment_pending(session: Session) -> int | None:
    """AKTIF subscriptions whose payment is ODEME_BEKLENIYOR."""
    # STUB: P3-L2 (#126)
    return None
