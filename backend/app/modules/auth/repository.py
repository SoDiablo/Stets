"""Database access for authentication. Owner: Kusai."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import User


def normalize_email(email: str) -> str:
    """E-mail addresses are stored and compared lower-case (FR-01: case-insensitive login).

    Python's lower() maps ASCII `I` to `i`. The database cannot do this for us: under
    utf8mb4_turkish_ci, `I` equals `ı` (dotless), so `YONETICI@…` would not match `yonetici@…`.
    """
    return email.strip().lower()


def get_user_by_email_for_update(session: Session, email: str) -> User | None:
    """Load the user and lock the row, so simultaneous logins cannot lose a failed attempt."""
    return session.scalar(
        select(User).where(User.email == normalize_email(email)).with_for_update(of=User)
    )
