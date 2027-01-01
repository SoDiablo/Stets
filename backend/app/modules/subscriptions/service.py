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

import enum
from dataclasses import dataclass
from datetime import date, datetime, time

from sqlalchemy.orm import Session

from app.core import audit
from app.core.audit import AuditAction
from app.core.errors import NotFoundError, ValidationFailedError
from app.core.models import RoleName, User
from app.core.pagination import Page, PageParams, apply_sort, paginate
from app.core.time import today_local
from app.modules.subscriptions import repository
from app.modules.subscriptions.models import (
    CreditMovement,
    CreditPool,
    Subscription,
    SubscriptionStatus,
)
from app.modules.subscriptions.models import CreditMovementType as CreditMovementType  # re-export
from app.modules.subscriptions.models import PaymentStatus as PaymentStatus
from app.modules.subscriptions.models import SubscriptionType as SubscriptionType
from app.modules.subscriptions.periods import SubscriptionPeriod, grace_ends_on, period_on
from app.modules.subscriptions.schemas import (
    CreditMovementOut,
    SubscriptionCreate,
    SubscriptionDetailOut,
    SubscriptionOut,
)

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


# PROVISIONAL: the approved scope gives the grace period (KAPSAM decision 7) but does not say
# whether package hours may still be used in it. Until it is decided they may (Kusai's contract
# counts the grace period as AKTIF). Changing this flag is the whole change.
PACKAGE_USABLE_IN_GRACE = True


def _period(subscription: Subscription, day: date) -> SubscriptionPeriod:
    return period_on(subscription.starts_on, subscription.ends_on, subscription.grace_days, day)


def _open_packages(packages: list[Subscription], day: date) -> list[Subscription]:
    """AKTIF packages that are not past their grace period. A package past it closes (decision 7)
    even if the daily closing job (P3-L3) has not set KAPANDI yet, so it counts as closed."""
    return [item for item in packages if _period(item, day) != SubscriptionPeriod.BITTI]


def _usable_packages(packages: list[Subscription], day: date) -> list[Subscription]:
    """Packages whose hours can be used on `day`: valid (started, not ended), and in the grace
    period only while PACKAGE_USABLE_IN_GRACE. A package that has not started is not usable yet."""
    usable = {SubscriptionPeriod.GECERLI}
    if PACKAGE_USABLE_IN_GRACE:
        usable.add(SubscriptionPeriod.EK_SURE)
    return [item for item in packages if _period(item, day) in usable]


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

    Dates are checked against today (Europe/Istanbul), the day the hour is used: a package past
    its grace period counts as closed; a package that has not started, or is empty, cannot pay,
    so a member whose open packages cannot pay gets False. Still provisional: the grace period
    (PACKAGE_USABLE_IN_GRACE), which package pays (_choose_package), and that an open package
    that cannot pay means False even next to another subscription type (open questions on #125).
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

    today = today_local()
    open_packages = _open_packages(
        repository.active_packages(session, member_user_id, locking=True), today
    )
    if not open_packages:
        return True
    packages = _usable_packages(open_packages, today)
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


def used_credit_for_reservation(session: Session, reservation_id: int) -> CreditMovementType | None:
    """Which hour this reservation used and still holds: TELAFI or PAKET; None if none.

    `reservations.cancel` gives back exactly that hour (P3-H2).
    """
    # STUB: P3-L1 (#125)
    return None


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
    _audit_created(session, actor, subscription)
    return subscription


def _audit_created(session: Session, actor: User, subscription: Subscription) -> None:
    """Audit entry for a new subscription (critical operation, #125 general rules).

    BLOCKED on Kusai (core/audit.py is shared): `audit.log` accepts only `AuditAction` members and
    SUBSCRIPTION_CREATED does not exist yet, so nothing is written today. As soon as the member is
    added, the entry is written here in the same transaction; the strict-xfail test
    `test_creating_a_subscription_writes_an_audit_entry` then fails as "XPASS" so this guard is
    removed on purpose, not forgotten.
    """
    action = getattr(AuditAction, "SUBSCRIPTION_CREATED", None)
    if action is None:
        return
    audit.log(
        session,
        actor.user_id,
        action,
        "subscription",
        subscription.subscription_id,
        details={
            "member_user_id": subscription.member_user_id,
            "subscription_type": subscription.subscription_type,
            "starts_on": subscription.starts_on,
            "ends_on": subscription.ends_on,
            "package_hours": subscription.package_hours,
        },
    )


def create_subscription(session: Session, actor: User, data: SubscriptionCreate) -> Subscription:
    """`add_subscription` in its own transaction (one commit). On any error nothing is committed;
    the request's session is closed and the database rolls everything back."""
    subscription = add_subscription(session, actor, data)
    session.commit()
    return subscription


# --- Staff list and detail (GET /subscriptions, GET /subscriptions/{id}) ------------------------

SUBSCRIPTION_NOT_FOUND = "Abonelik bulunamadı."


def _out(row, remaining: int | None, today: date) -> dict:
    item, member_name, member_email, created_by_name = row
    return {
        "subscription_id": item.subscription_id,
        "member_user_id": item.member_user_id,
        "member_name": member_name,
        "member_email": member_email,
        "subscription_type": item.subscription_type,
        "facility_id": item.facility_id,
        "starts_on": item.starts_on,
        "ends_on": item.ends_on,
        "grace_days": item.grace_days,
        "grace_ends_on": grace_ends_on(item.ends_on, item.grace_days),
        "period": _period(item, today),
        "package_hours": item.package_hours,
        "remaining_hours": remaining,
        "fixed_weekday": item.fixed_weekday,
        "fixed_start_time": item.fixed_start_time,
        "payment_status": item.payment_status,
        "status": item.status,
        "created_at": item.created_at,
        "created_by_name": created_by_name,
    }


def _package_ids(rows) -> list[int]:
    return [
        row[0].subscription_id for row in rows if row[0].subscription_type == SubscriptionType.PAKET
    ]


def list_subscriptions(
    session: Session,
    params: PageParams,
    *,
    q: str | None = None,
    member_user_id: int | None = None,
    subscription_type: SubscriptionType | None = None,
    status: SubscriptionStatus | None = None,
    sort: str | None = None,
) -> Page[SubscriptionOut]:
    """Staff list, newest first by default. Read only."""
    statement = apply_sort(
        repository.subscriptions_query(
            q=q, member_user_id=member_user_id, subscription_type=subscription_type, status=status
        ),
        sort,
        repository.SORT_FIELDS,
        default="-created_at",
    ).order_by(Subscription.subscription_id.desc())
    page = paginate(session, statement, params)
    balances = repository.package_balances(session, _package_ids(page.items))
    today = today_local()
    return Page[SubscriptionOut](
        items=[
            SubscriptionOut(**_out(row, balances.get(row[0].subscription_id), today))
            for row in page.items
        ],
        total=page.total,
        page=page.page,
        page_size=page.page_size,
    )


def get_subscription(session: Session, subscription_id: int) -> SubscriptionDetailOut:
    """One subscription with the package's credit movements (404 if it does not exist)."""
    row = repository.subscription_with_names(session, subscription_id)
    if row is None:
        raise NotFoundError(SUBSCRIPTION_NOT_FOUND)
    balances = repository.package_balances(session, _package_ids([row]))
    item = row[0]
    return SubscriptionDetailOut(
        **_out(row, balances.get(item.subscription_id), today_local()),
        member_makeup_hours=repository.makeup_balance(session, item.member_user_id),
        movements=[
            CreditMovementOut(
                movement_id=movement.movement_id,
                movement_type=movement.movement_type,
                pool=movement.pool,
                hours=movement.hours,
                reservation_id=movement.reservation_id,
                note=movement.note,
                created_at=movement.created_at,
                created_by_name=creator_name,
            )
            for movement, creator_name in repository.subscription_movements(
                session, item.subscription_id
            )
        ],
    )


# --- Read interfaces for other modules ------------------------------------------------------------


@dataclass(frozen=True)
class SubscriptionSummary:
    """One subscription as other modules see it. Dates are local calendar dates."""

    subscription_id: int
    subscription_type: SubscriptionType
    facility_id: int | None  # the area of SABIT_SAAT, optional for SINIRSIZ
    starts_on: date
    ends_on: date
    grace_days: int  # grace period after ends_on, then it closes (KAPSAM decision 7, P3-L3)
    package_hours: int | None = None  # PAKET only: hours of the period
    remaining_hours: int | None = None  # PAKET only: balance of its credit movements
    fixed_weekday: int | None = None  # SABIT_SAAT only, 0 = Monday
    fixed_start_time: time | None = None  # SABIT_SAAT only, local time
    renewal_requested_at: datetime | None = None  # UTC


def get_active_for_user(session: Session, member_user_id: int) -> list[SubscriptionSummary]:
    """The member's AKTIF subscriptions (the grace period included), earliest `ends_on` first.

    A list: a member can hold, for example, an unlimited and a fixed-hour subscription. Read only.
    This is what the member *holds* (display), not what they may use now: it includes a
    subscription that has not started yet, and one in its grace period. A subscription past its
    grace period is left out even while its status is still AKTIF: it closes then (KAPSAM decision
    7); setting KAPANDI is the daily job of P3-L3 (#127). Callers that decide eligibility check
    the dates themselves (`period_on` in subscriptions/periods.py).
    """
    today = today_local()
    subscriptions = [
        item
        for item in repository.active_subscriptions(session, member_user_id)
        if _period(item, today) != SubscriptionPeriod.BITTI
    ]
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


class SubscriptionState(enum.StrEnum):
    """Where a subscription stands today (Europe/Istanbul), for the Abonelikler report (P3-L5)."""

    AKTIF = "AKTIF"  # not ended; also one that has not started yet
    EK_SURE = "EK_SURE"  # ends_on is past, the grace period is not
    KAPANDI = "KAPANDI"  # status KAPANDI, or past the grace period (even before the job closes it)


@dataclass(frozen=True)
class SubscriptionReportFilters:
    """Filters of the Abonelikler report (P3-L5); None = no filter."""

    subscription_type: SubscriptionType | None = None
    state: SubscriptionState | None = None
    payment_status: PaymentStatus | None = None
    ends_from: date | None = None  # ends_on on or after this day
    ends_to: date | None = None  # ends_on on or before this day


@dataclass(frozen=True)
class SubscriptionReportRow:
    """One line of the Abonelikler report. Dates are local calendar dates."""

    subscription_id: int
    member_name: str
    subscription_type: SubscriptionType
    facility_id: int | None  # the report looks up the name; this module may not read facilities
    starts_on: date
    ends_on: date
    remaining_hours: int | None  # PAKET only: balance of its credit movements
    state: SubscriptionState
    payment_status: PaymentStatus


def list_for_report(
    session: Session, filters: SubscriptionReportFilters
) -> list[SubscriptionReportRow]:
    """Every subscription that matches, earliest `ends_on` first, then the lowest id. Read-only.

    No paging: the report pages the rows itself. Filters are combined with AND; `ends_from` and
    `ends_to` are both included and compare `ends_on` itself, without the grace days.
    """
    # STUB: P3-L1 (#125)
    return []


def get_payment_status(session: Session, subscription_id: int) -> PaymentStatus:
    """Payment state of one subscription."""
    # STUB: P3-L2 (#126)
    return PaymentStatus.ODEME_BEKLENIYOR
