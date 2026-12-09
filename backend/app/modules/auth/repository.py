"""Database access for authentication. Owner: Kusai."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import User
from app.core.security import normalize_email


def get_user_by_email_for_update(session: Session, email: str) -> User | None:
    """Load the user and lock the row, so simultaneous logins cannot lose a failed attempt."""
    return session.scalar(
        select(User).where(User.email == normalize_email(email)).with_for_update(of=User)
    )
