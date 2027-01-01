"""QR entry/exit — dashboard counts (P3-K5). Read-only; only the read layer calls them."""

from sqlalchemy.orm import Session

from app.modules.access import repository


def count_inside(session: Session) -> int:
    """Members who are inside now: their last accepted access log is GIRIS (as in entry_rules)."""
    return len(repository.open_entries(session))
