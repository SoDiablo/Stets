"""Subscriptions and hour credits — service layer. Owner: Lina (P3-L1–L3).

Other modules import only this file. Both functions run inside the caller's transaction (no commit).
"""

from sqlalchemy.orm import Session

from app.modules.subscriptions.models import CreditMovementType as CreditMovementType  # re-export


def consume_credit(session: Session, member_user_id: int, reservation_id: int) -> bool:
    """Use 1 hour for a reservation: make-up (TELAFI) hours first, then the active package.

    Returns False when the member has no credit left (the reservation must be refused). Members
    without a package (unlimited, fixed-hour) need no credit and get True.
    """
    # STUB: P3-L1 (#125)
    return True


def grant_credit(
    session: Session,
    member_user_id: int,
    movement_type: CreditMovementType,
    *,
    hours: int = 1,
    reservation_id: int | None = None,
    note: str | None = None,
) -> None:
    """Give hours back (IADE, free cancellation) or add a make-up right (TELAFI, P3-Hi3)."""
    # STUB: P3-L1 (#125)
    return None
