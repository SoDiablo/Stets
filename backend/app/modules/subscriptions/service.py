"""Subscriptions and hour credits — service layer. Owner: Lina (P3-L1–L3).

Other modules import only this file. The credit functions and `add_subscription` run inside the
caller's transaction (no commit); `create_subscription` owns its transaction.

Credit model (P3-F0 tables): every change is one insert-only `credit_movements` row; a pool's
balance is the sum of its `hours`. Two pools per member: TELAFI (make-up hours on the account,
KAPSAM decision 3) and PAKET (bound to one package subscription).

Concurrency: the credit functions first take the member lock (`_lock_member_credit`), then read
balances with locking reads (repository `locking=True`), so two requests for the same member are
handled one after the other and the second sees the first one's movement.
"""

from dataclasses import dataclass
from datetime import date, datetime, time

from sqlalchemy.orm import Session

from app.core.errors import ValidationFailedError
from app.core.models import RoleName, User
from app.modules.subscriptions import repository
from app.modules.subscriptions.models import CreditMovement, CreditPool, Subscription
from app.modules.subscriptions.models import CreditMovementType as CreditMovementType  # re-export
from app.modules.subscriptions.models import PaymentStatus as PaymentStatus
from app.modules.subscriptions.models import SubscriptionType as SubscriptionType
from app.modules.subscriptions.schemas import SubscriptionCreate

MEMBER_NOT_FOUND = "Üye hesabı bulunamadı."
NOT_A_MEMBER = "Abonelik yalnızca üye hesabına tanımlanır."
MEMBER_INACTIVE = "Pasif üye hesabına abonelik tanımlanamaz."


# --- Member lock (pending Kusai's confirmation) ---------------------------------------------------


def _lock_member_credit(session: Session, member_user_id: int) -> None:
    """Serialize every credit change of one member: lock the member's `users` row until the
    caller's transaction ends (SELECT ... FOR UPDATE).

    The TELAFI pool has no row of its own to lock, so the member row is the one place both pools
    meet. The access module locks the same row for its per-member entry decision. This mechanism
    waits for Kusai's confirmation; if another one is chosen, only this function changes.
    Lock order for callers: their own rows (e.g. the reservation) first, then this.
    """
    repository.get_user(session, member_user_id, for_update=True)


# --- Pending business decisions (isolated on purpose, see the #125 report) ------------------------


def _usable_packages(packages: list[Subscription]) -> list[Subscription]:
    """PROVISIONAL - not the final validity rule. Packages a reservation may use: only the
    subscription status (AKTIF) is checked. Whether a start in the future, the end date, the grace
    period or credit expiry limit the use is not decided yet (open question on #125)."""
    return packages


def _choose_package(candidates: list[Subscription]) -> Subscription:
    """PROVISIONAL - which package pays when the member holds more than one with hours left is
    not decided yet (open question on #125). Until then the one that ends first (then the oldest)
    pays, so the result is deterministic."""
    return min(candidates, key=lambda item: (item.ends_on, item.subscription_id))


# --- Hour credits (contracts published in P3-F0) --------------------------------------------------


def consume_credit(session: Session, member_user_id: int, reservation_id: int) -> bool:
    """Use 1 hour for a reservation: make-up (TELAFI) hours first, then the active package.

    Returns False when the member has no credit left (the reservation must be refused). Members
    without a package (unlimited, fixed-hour) need no credit and get True.

    Runs in the caller's transaction and never commits. Calling it again for a reservation that
    has already paid and was not refunded changes nothing and returns True.

    The caller passes the reservation's own member: this module may not read the reservations
    table (test_import_graph.py), so it cannot check that the reservation belongs to that member.
    Which packages count is provisional (_usable_packages, _choose_package); a member with an
    AKTIF package that is empty gets False even if they also hold another subscription type
    (the contract's 'without a package' read literally; open question on #125).
    """
    _lock_member_credit(session, member_user_id)
    already_used = repository.reservation_usage(
        session, member_user_id, reservation_id, locking=True
    )
    if sum(movement.hours for movement in already_used) < 0:
        return True

    if repository.makeup_balance(session, member_user_id, locking=True) > 0:
        _add(
            session,
            member_user_id,
            CreditPool.TELAFI,
            CreditMovementType.KULLANIM,
            -1,
            reservation_id=reservation_id,
        )
        return True

    packages = _usable_packages(repository.active_packages(session, member_user_id, locking=True))
    if not packages:
        return True
    balances = repository.package_balances(
        session, [item.subscription_id for item in packages], locking=True
    )
    candidates = [item for item in packages if balances[item.subscription_id] > 0]
    if not candidates:
        return False
    package = _choose_package(candidates)
    _add(
        session,
        member_user_id,
        CreditPool.PAKET,
        CreditMovementType.KULLANIM,
        -1,
        subscription_id=package.subscription_id,
        reservation_id=reservation_id,
    )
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
    """Give hours back (IADE, free cancellation) or add a make-up right (TELAFI, P3-Hi3).

    IADE needs the reservation: the hours it used go back to the pool they came from (TELAFI or
    the same package). A reservation that used nothing, or was already refunded, changes nothing.
    `hours` must equal what the reservation used. TELAFI adds `hours` (> 0) to the member's
    TELAFI pool; `reservation_id` is optional there (e.g. the postponed reservation).
    Runs in the caller's transaction and never commits. ValueError for a wrong call.
    """
    movement_type = CreditMovementType(movement_type)
    if hours <= 0:
        raise ValueError("hours must be greater than 0")

    if movement_type == CreditMovementType.TELAFI:
        _lock_member_credit(session, member_user_id)
        _add(
            session,
            member_user_id,
            CreditPool.TELAFI,
            CreditMovementType.TELAFI,
            hours,
            reservation_id=reservation_id,
            note=note,
        )
        return

    if movement_type != CreditMovementType.IADE:
        raise ValueError(f"grant_credit gives back IADE or TELAFI hours, not {movement_type}")
    if reservation_id is None:
        raise ValueError("IADE needs the reservation_id whose hours are given back")

    _lock_member_credit(session, member_user_id)
    used: dict[tuple[CreditPool, int | None], int] = {}
    for movement in repository.reservation_usage(
        session, member_user_id, reservation_id, locking=True
    ):
        key = (movement.pool, movement.subscription_id)
        used[key] = used.get(key, 0) - movement.hours
    to_refund = {key: amount for key, amount in used.items() if amount > 0}
    if not to_refund:
        return
    if hours != sum(to_refund.values()):
        raise ValueError(
            f"IADE of {hours} hour(s), but reservation {reservation_id} used "
            f"{sum(to_refund.values())}"
        )
    for (pool, subscription_id), amount in to_refund.items():
        _add(
            session,
            member_user_id,
            pool,
            CreditMovementType.IADE,
            amount,
            subscription_id=subscription_id,
            reservation_id=reservation_id,
            note=note,
        )


def _add(
    session: Session,
    member_user_id: int,
    pool: CreditPool,
    movement_type: CreditMovementType,
    hours: int,
    *,
    subscription_id: int | None = None,
    reservation_id: int | None = None,
    note: str | None = None,
    created_by: int | None = None,
) -> CreditMovement:
    return repository.add_movement(
        session,
        CreditMovement(
            member_user_id=member_user_id,
            pool=pool,
            subscription_id=subscription_id,
            reservation_id=reservation_id,
            movement_type=movement_type,
            hours=hours,
            note=note,
            created_by=created_by,
        ),
    )


# --- Subscriptions --------------------------------------------------------------------------------


def _member_or_error(session: Session, member_user_id: int) -> User:
    member = repository.get_user(session, member_user_id)
    if member is None:
        raise ValidationFailedError({"member_user_id": MEMBER_NOT_FOUND})
    if member.role.role_name != RoleName.UYE:
        raise ValidationFailedError({"member_user_id": NOT_A_MEMBER})
    if not member.is_active:
        raise ValidationFailedError({"member_user_id": MEMBER_INACTIVE})
    return member


def add_subscription(session: Session, actor: User, data: SubscriptionCreate) -> Subscription:
    """Define a SINIRSIZ or PAKET subscription on an active member's account, inside the
    caller's transaction (no commit). A package gets its hours as one PAKET movement in the same
    transaction. Payment starts as ODEME_BEKLENIYOR (database default, P3-L2). The role check is
    the router's (Yönetici, Teknik Personel)."""
    member = _member_or_error(session, data.member_user_id)
    subscription_type = SubscriptionType(data.subscription_type)
    subscription = repository.add_subscription(
        session,
        Subscription(
            member_user_id=member.user_id,
            subscription_type=subscription_type,
            starts_on=data.starts_on,
            ends_on=data.ends_on,
            package_hours=data.package_hours,
            created_by=actor.user_id,
        ),
    )
    if subscription_type == SubscriptionType.PAKET:
        _lock_member_credit(session, member.user_id)
        _add(
            session,
            member.user_id,
            CreditPool.PAKET,
            CreditMovementType.PAKET,
            data.package_hours,
            subscription_id=subscription.subscription_id,
            created_by=actor.user_id,
        )
    return subscription


def create_subscription(session: Session, actor: User, data: SubscriptionCreate) -> Subscription:
    """`add_subscription` in its own transaction (one commit)."""
    subscription = add_subscription(session, actor, data)
    session.commit()
    return subscription


# --- Read interfaces for other modules ------------------------------------------------------------


@dataclass(frozen=True)
class SubscriptionSummary:
    """One subscription as other modules see it. Dates are local calendar dates."""

    subscription_id: int
    subscription_type: SubscriptionType
    facility_id: int | None  # the area of SABIT_SAAT, optional for SINIRSIZ
    starts_on: date
    ends_on: date
    grace_days: int  # usable this many days after ends_on, then it closes (P3-L3)
    package_hours: int | None = None  # PAKET only: hours of the period
    remaining_hours: int | None = None  # PAKET only: balance of its credit movements
    fixed_weekday: int | None = None  # SABIT_SAAT only, 0 = Monday
    fixed_start_time: time | None = None  # SABIT_SAAT only, local time
    renewal_requested_at: datetime | None = None  # UTC


def get_active_for_user(session: Session, member_user_id: int) -> list[SubscriptionSummary]:
    """The member's AKTIF subscriptions (the grace period included), earliest `ends_on` first.

    A list: a member can hold, for example, an unlimited and a fixed-hour subscription.
    Read only. PROVISIONAL: filters by status only, not by date, so a subscription past its end
    stays listed until it is closed (closing after the grace period is P3-L3, #127); this is not
    the final validity rule.
    """
    subscriptions = repository.active_subscriptions(session, member_user_id)
    balances = repository.package_balances(
        session,
        [
            item.subscription_id
            for item in subscriptions
            if item.subscription_type == SubscriptionType.PAKET
        ],
    )
    return [
        SubscriptionSummary(
            subscription_id=item.subscription_id,
            subscription_type=item.subscription_type,
            facility_id=item.facility_id,
            starts_on=item.starts_on,
            ends_on=item.ends_on,
            grace_days=item.grace_days,
            package_hours=item.package_hours,
            remaining_hours=balances.get(item.subscription_id),
            fixed_weekday=item.fixed_weekday,
            fixed_start_time=item.fixed_start_time,
            renewal_requested_at=item.renewal_requested_at,
        )
        for item in subscriptions
    ]


def get_makeup_hours(session: Session, member_user_id: int) -> int:
    """Unused make-up hours on the member's account (balance of the TELAFI pool)."""
    return repository.makeup_balance(session, member_user_id)


def get_payment_status(session: Session, subscription_id: int) -> PaymentStatus:
    """Payment state of one subscription."""
    # STUB: P3-L2 (#126)
    return PaymentStatus.ODEME_BEKLENIYOR
