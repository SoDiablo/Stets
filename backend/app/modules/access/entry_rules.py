"""Entry and exit rules (P3-H4). Owner: Hussam. Only this package's service.py calls them.

They only decide. `service.check_in / check_out` lock the member's row first (two gates cannot
decide for one member at the same time) and write the access log and the commit is the caller's.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session


@dataclass(frozen=True)
class AccessDecision:
    accepted: bool
    reason: str | None = None  # Turkish refusal reason shown on the gate screen
    # What gave the right to enter; written to the access log.
    reservation_id: int | None = None
    subscription_id: int | None = None


def entry_decision(session: Session, member_user_id: int, facility_id: int) -> AccessDecision:
    """May the member enter this area now (30-min early entry, anti-passback, valid booking)?"""
    # STUB: P3-H4 (#124)
    return AccessDecision(accepted=True)


def exit_decision(session: Session, member_user_id: int, facility_id: int) -> AccessDecision:
    """May the member leave this area now (only someone who is inside)?"""
    # STUB: P3-H4 (#124)
    return AccessDecision(accepted=True)
