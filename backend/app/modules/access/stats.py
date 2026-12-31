"""QR entry/exit — dashboard counts (P3-K5). Read-only; only the read layer calls them.

`None` = not built yet: the dashboard shows "Veri hazırlanıyor" instead of a made-up number. The
owner fills the function and changes its return type to `int`.
"""

from sqlalchemy.orm import Session


def count_inside(session: Session) -> int | None:
    """Members who are inside now: their last accepted access log is GIRIS (as in entry_rules)."""
    # STUB: P3-H4 (#124)
    return None
