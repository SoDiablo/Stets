"""Notifications — service layer. Owner: Kusai (P3-K3). Other modules import only this file."""

from sqlalchemy.orm import Session


def notify_user(
    session: Session,
    user_id: int,
    title: str,
    message: str,
    *,
    entity_type: str | None = None,
    entity_id: int | None = None,
) -> None:
    """Add an in-app notification for one user inside the caller's transaction (no commit)."""
    # STUB: P3-K3 (#117)
    return None
