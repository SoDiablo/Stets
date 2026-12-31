"""QR entry/exit — service layer. Owner: Kusai (P3-K4); the entry rules are P3-H4 (Hussam).

Every entry method (QR Okut, QR Oluştur, staff access QR) calls these two functions.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.modules.access.models import AccessMethod as AccessMethod  # re-export


@dataclass(frozen=True)
class AccessDecision:
    accepted: bool
    reason: str | None = None  # Turkish refusal reason shown on the gate screen


def check_in(
    session: Session,
    member_user_id: int,
    facility_id: int,
    method: AccessMethod,
    *,
    point_id: int | None = None,
    pass_id: int | None = None,
    reader_user_id: int | None = None,
) -> AccessDecision:
    """Decide and log one entry attempt (30-min early entry, anti-passback, valid booking)."""
    # STUB: P3-H4 (#124)
    return AccessDecision(accepted=True)


def check_out(
    session: Session,
    member_user_id: int,
    facility_id: int,
    method: AccessMethod,
    *,
    point_id: int | None = None,
    pass_id: int | None = None,
    reader_user_id: int | None = None,
) -> AccessDecision:
    """Decide and log one exit attempt."""
    # STUB: P3-H4 (#124)
    return AccessDecision(accepted=True)
