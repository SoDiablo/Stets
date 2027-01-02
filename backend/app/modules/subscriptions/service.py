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
from collections.abc import Collection
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core import audit
from app.core.audit import AuditAction
from app.core.errors import ConflictError, NotFoundError, ValidationFailedError
from app.core.models import RoleName, User
from app.core.pagination import Page, PageParams, apply_sort, paginate
from app.core.time import format_date, today_local, utc_now
from app.modules.subscriptions import repository
from app.modules.subscriptions.management import history
from app.modules.subscriptions.management.schemas import HistoryEvent as HistoryEvent
from app.modules.subscriptions.management.schemas import HistoryKind as HistoryKind
from app.modules.subscriptions.models import (
    CreditMovement,
    CreditPool,
    SubscriptionStatus,
)
from app.modules.subscriptions.models import CreditMovementType as CreditMovementType  # re-export
from app.modules.subscriptions.models import PaymentMethod as PaymentMethod
from app.modules.subscriptions.models import PaymentStatus as PaymentStatus
from app.modules.subscriptions.models import Subscription as Subscription
from app.modules.subscriptions.models import SubscriptionType as SubscriptionType
from app.modules.subscriptions.payments import service as payments
from app.modules.subscriptions.payments.schemas import (
    PaymentOverviewOut as PaymentOverviewOut,  # re-export
)
from app.modules.subscriptions.payments.service import METHOD_LABELS as METHOD_LABELS
from app.modules.subscriptions.payments.service import PaymentFilter as PaymentFilter
from app.modules.subscriptions.payments.service import PaymentFilters as PaymentFilters
from app.modules.subscriptions.payments.service import monthly_collections as monthly_collections
from app.modules.subscriptions.payments.service import payment_overview as payment_overview
from app.modules.subscriptions.periods import SubscriptionPeriod, grace_ends_on, period_on
from app.modules.subscriptions.plans import service as plans
from app.modules.subscriptions.pricing import PaymentState as PaymentState
from app.modules.subscriptions.pricing import final_price, next_period, period_price
from app.modules.subscriptions.schemas import (
    CreditMovementOut,
    FixedSubscriptionCreate,
    MemberPayment,
    MemberSubscriptionMoney,
    NextPeriodOut,
    NoteOut,
    PaymentRowOut,
    PlanChoice,
    SubscriptionCreate,
    SubscriptionDetailOut,
    SubscriptionOut,
)
from app.modules.subscriptions.schemas import FixedSlotPeriod as FixedSlotPeriod  # re-export

MEMBER_NOT_FOUND = "Üye hesabı bulunamadı."
NOT_A_MEMBER = "Abonelik yalnızca üye hesabına tanımlanır."
MEMBER_INACTIVE = "Pasif üye hesabına abonelik tanımlanamaz."
PLAN_NOT_FOUND = "Abonelik planı bulunamadı."
PLAN_NOT_OFFERED = "Bu plan artık sunulmuyor. Başka bir plan seçin."
PLAN_OTHER_TYPE = "Abonelik türü planın türüyle aynı olmalıdır."
PRICE_NEEDS_PLAN = "Fiyat girmek için bir plan seçin."
OVERLAP = (
    "Üyenin bu tarihlerde aynı türde bir aboneliği var ({periods}). "
    "Yine de tanımlamak için onaylayın."
)


# --- Member lock ------------------------------------------------------------------------------


def _lock_member_credit(session: Session, member_user_id: int) -> None:
    """Serialize every credit change of one member: lock the member's `users` row until the
    caller's transaction ends (SELECT ... FOR UPDATE OF users).

    The TELAFI pool has no row of its own to lock, so the member row is the one place both pools
    meet. Bookings and cancellations (reservations) lock the same row first, so the order is
    always: member row, then this module's rows.
    """
    repository.get_user(session, member_user_id, for_update=True)


# --- Which subscription pays (approved rules, #125) --------------------------------------------


def _period(subscription: Subscription, day: date) -> SubscriptionPeriod:
    return period_on(subscription.starts_on, subscription.ends_on, subscription.grace_days, day)


# Usable today: started and not past the grace period. Package hours may be used in the 5-day
# grace period (approved on #125).
_USABLE = frozenset({SubscriptionPeriod.GECERLI, SubscriptionPeriod.EK_SURE})


def _choose_package(candidates: list[Subscription]) -> Subscription:
    """When several packages can pay, the one that ends first pays (then the oldest)."""
    return min(candidates, key=lambda item: (item.ends_on, item.subscription_id))


# --- Hour credits (contracts published in P3-F0) --------------------------------------------------


def consume_credit(session: Session, member_user_id: int, reservation_id: int) -> bool:
    """Use 1 hour for a reservation, following the approved rules (#125):

    - A usable SINIRSIZ subscription (started, not past its grace period) books without credit:
      True, nothing used, even next to an empty or closed package.
    - No open package (no subscription at all, only SABIT_SAAT, or only closed / lapsed
      packages): True, nothing used. SABIT_SAAT does not pay for other bookings.
    - Otherwise the member books with a package: TELAFI (make-up) hours first, then the usable
      package that ends first; package hours may be used in the grace period.
    - False (the reservation must be refused) only when the member's paying subscriptions are
      packages and none of them can give an hour now (empty, or not started yet).

    Every used hour is one KULLANIM movement (-1) linked to the reservation, in the pool it came
    from (TELAFI or PAKET). Runs in the caller's transaction and never commits. Calling it again
    for a reservation that has already paid and was not refunded changes nothing and returns
    True. The caller passes the reservation's own member: this module may not read the
    reservations table (test_import_graph.py), so it cannot check that itself.
    """
    _lock_member_credit(session, member_user_id)
    already_used = repository.reservation_usage(
        session, member_user_id, reservation_id, locking=True
    )
    if sum(movement.hours for movement in already_used) < 0:
        return True

    today = today_local()
    held = [
        item
        for item in repository.active_subscriptions(session, member_user_id, locking=True)
        if _period(item, today) != SubscriptionPeriod.BITTI
    ]
    if any(
        item.subscription_type == SubscriptionType.SINIRSIZ and _period(item, today) in _USABLE
        for item in held
    ):
        return True
    packages = [item for item in held if item.subscription_type == SubscriptionType.PAKET]
    if not packages:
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

    usable = [item for item in packages if _period(item, today) in _USABLE]
    balances = repository.package_balances(
        session, [item.subscription_id for item in usable], locking=True
    )
    candidates = [item for item in usable if balances[item.subscription_id] > 0]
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

    `reservations.cancel` gives back exactly that hour (P3-H2). None when it used no hour or
    the hour was already given back (IADE). Only KULLANIM and IADE movements count: a TELAFI
    right granted for the same reservation (postponement) is a new right, not a refund.
    A locking read, so the caller (which holds the member lock) sees the latest movements.
    """
    held: dict[CreditPool, int] = {}
    for movement in repository.usage_by_reservation(session, reservation_id, locking=True):
        held[movement.pool] = held.get(movement.pool, 0) - movement.hours
    if held.get(CreditPool.TELAFI, 0) > 0:
        return CreditMovementType.TELAFI
    if held.get(CreditPool.PAKET, 0) > 0:
        return CreditMovementType.PAKET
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
    """The active member, locked: what follows is checked and saved for one member at a time."""
    member = repository.get_user(session, member_user_id, for_update=True)
    if member is None:
        raise ValidationFailedError({"member_user_id": MEMBER_NOT_FOUND})
    if member.role.role_name != RoleName.UYE:
        raise ValidationFailedError({"member_user_id": NOT_A_MEMBER})
    if not member.is_active:
        raise ValidationFailedError({"member_user_id": MEMBER_INACTIVE})
    return member


def _check_overlap(
    session: Session, data: SubscriptionCreate | FixedSubscriptionCreate, kind: SubscriptionType
) -> None:
    """A second subscription of the same type on the same days is usually a mistake: staff must
    confirm it."""
    if data.confirm_overlap:
        return
    found = repository.overlapping(session, data.member_user_id, kind, data.starts_on, data.ends_on)
    if found:
        periods = ", ".join(
            f"{format_date(item.starts_on)} – {format_date(item.ends_on)}" for item in found
        )
        raise ConflictError(
            OVERLAP.format(periods=periods),
            details={"overlapping_subscription_ids": [item.subscription_id for item in found]},
        )


def _plan_columns(
    session: Session,
    data: SubscriptionCreate | FixedSubscriptionCreate,
    kind: SubscriptionType,
    *,
    renewal: bool,
) -> dict:
    """The plan and price columns. The list price is copied from the plan, so a later change of
    the plan never reaches this subscription; the final price is calculated here. A renewal may
    use a plan that is no longer offered."""
    if data.plan_id is None:
        prices = PlanChoice.model_fields.keys() - {"plan_id", "confirm_overlap"}
        if any(getattr(data, name) is not None for name in prices):
            raise ValidationFailedError({"plan_id": PRICE_NEEDS_PLAN})
        return {}
    plan = repository.get_plan(session, data.plan_id)
    if plan is None:
        raise ValidationFailedError({"plan_id": PLAN_NOT_FOUND})
    if plan.subscription_type != kind:
        raise ValidationFailedError({"plan_id": PLAN_OTHER_TYPE})
    if not renewal and not plans.is_offered(plan, today_local()):
        raise ValidationFailedError({"plan_id": PLAN_NOT_OFFERED})
    list_price = period_price(plan, data.starts_on, data.ends_on)
    return {
        "plan_id": plan.plan_id,
        "package_hours": plan.package_hours,
        "list_price": list_price,
        "discount_percent": data.discount_percent,
        "custom_price": data.custom_price,
        "price": final_price(list_price, data.discount_percent, data.custom_price),
        "renewal_discount_percent": data.renewal_discount_percent,
        "renewal_price": data.renewal_price,
    }


def add_subscription(
    session: Session, actor: User, data: SubscriptionCreate, *, renewal: bool = False
) -> Subscription:
    """Define a SINIRSIZ or PAKET subscription on an active member's account, inside the
    caller's transaction (no commit). A package gets its hours as one PAKET movement in the same
    transaction. Payment starts as ODEME_BEKLENIYOR (database default, P3-L2). The role check is
    the router's (Yönetici, Teknik Personel)."""
    member = _member_or_error(session, data.member_user_id)
    subscription_type = SubscriptionType(data.subscription_type)
    _check_overlap(session, data, subscription_type)
    values = {"package_hours": data.package_hours} | _plan_columns(
        session, data, subscription_type, renewal=renewal
    )
    subscription = repository.add_subscription(
        session,
        Subscription(
            member_user_id=member.user_id,
            subscription_type=subscription_type,
            starts_on=data.starts_on,
            ends_on=data.ends_on,
            created_by=actor.user_id,
            created_at=utc_now(),
            **values,
        ),
    )
    if subscription_type == SubscriptionType.PAKET:
        _add(
            session,
            member.user_id,
            CreditPool.PAKET,
            CreditMovementType.PAKET,
            subscription.package_hours,
            subscription_id=subscription.subscription_id,
            created_by=actor.user_id,
        )
    _audit_created(session, actor, subscription, data.price_reason)
    return subscription


def add_fixed_subscription(
    session: Session, actor: User, data: FixedSubscriptionCreate, *, renewal: bool = False
) -> Subscription:
    """Define a SABIT_SAAT subscription on an active member's account, inside the caller's
    transaction (no commit). Only the subscription row and its audit entry: the reservations of
    the period are created by the caller, reservations/fixed_slots.py, in the same transaction
    (this module may not import reservations)."""
    member = _member_or_error(session, data.member_user_id)
    _check_overlap(session, data, SubscriptionType.SABIT_SAAT)
    values = _plan_columns(session, data, SubscriptionType.SABIT_SAAT, renewal=renewal)
    subscription = repository.add_subscription(
        session,
        Subscription(
            member_user_id=member.user_id,
            subscription_type=SubscriptionType.SABIT_SAAT,
            facility_id=data.facility_id,
            starts_on=data.starts_on,
            ends_on=data.ends_on,
            fixed_weekday=data.fixed_weekday,
            fixed_start_time=data.fixed_start_time,
            created_by=actor.user_id,
            created_at=utc_now(),
            **values,
        ),
    )
    _audit_created(session, actor, subscription, data.price_reason)
    return subscription


def _audit_created(
    session: Session, actor: User, subscription: Subscription, price_reason: str | None
) -> None:
    """Audit entry for a new subscription (critical operation, #125 general rules)."""
    if subscription.price == 0:  # nothing to collect
        payments.sync_status(subscription, subscription.price, actor)
        session.flush()
    priced = (
        {
            "plan_id": subscription.plan_id,
            "list_price": subscription.list_price,
            "discount_percent": subscription.discount_percent,
            "custom_price": subscription.custom_price,
            "price": subscription.price,
            "price_reason": price_reason,
            "renewal_discount_percent": subscription.renewal_discount_percent,
            "renewal_price": subscription.renewal_price,
        }
        if subscription.plan_id is not None
        else {}
    )
    audit.log(
        session,
        actor.user_id,
        AuditAction.SUBSCRIPTION_CREATED,
        "subscription",
        subscription.subscription_id,
        details={
            "member_user_id": subscription.member_user_id,
            "subscription_type": subscription.subscription_type,
            "starts_on": subscription.starts_on,
            "ends_on": subscription.ends_on,
            "package_hours": subscription.package_hours,
            "facility_id": subscription.facility_id,
            "fixed_weekday": subscription.fixed_weekday,
            "fixed_start_time": subscription.fixed_start_time,
            **priced,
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


def _out(row, remaining: int | None, paid, today: date) -> dict:
    item, member_name, member_email, created_by_name, plan_name = row
    return {
        **payments.money_out(item, plan_name, paid, today),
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
        "paid_at": item.paid_at,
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
    payment_status: PaymentStatus | None = None,
    sort: str | None = None,
) -> Page[SubscriptionOut]:
    """Staff list, newest first by default. Read only."""
    statement = apply_sort(
        repository.subscriptions_query(
            q=q,
            member_user_id=member_user_id,
            subscription_type=subscription_type,
            status=status,
            payment_status=payment_status,
        ),
        sort,
        repository.SORT_FIELDS,
        default="-created_at",
    ).order_by(Subscription.subscription_id.desc())
    page = paginate(session, statement, params)
    balances = repository.package_balances(session, _package_ids(page.items))
    paid = repository.paid_totals(session, [row[0].subscription_id for row in page.items])
    today = today_local()
    return Page[SubscriptionOut](
        items=[
            SubscriptionOut(**_out(row, balances.get(key), paid.get(key), today))
            for row in page.items
            for key in (row[0].subscription_id,)
        ],
        total=page.total,
        page=page.page,
        page_size=page.page_size,
    )


def _user_name(session: Session, user_id: int | None) -> str | None:
    user = repository.get_user(session, user_id) if user_id is not None else None
    return user.full_name if user else None


def get_subscription(session: Session, subscription_id: int) -> SubscriptionDetailOut:
    """One subscription with the package's credit movements (404 if it does not exist)."""
    row = repository.subscription_with_names(session, subscription_id)
    if row is None:
        raise NotFoundError(SUBSCRIPTION_NOT_FOUND)
    balances = repository.package_balances(session, _package_ids([row]))
    item = row[0]
    rows = repository.payments_of(session, [subscription_id])
    notes = repository.notes_of(session, [subscription_id])
    names = repository.user_names(
        session, {row.recorded_by for row in rows} | {note.created_by for note in notes}
    )
    net = payments.net_amounts(rows)
    paid = sum((row.amount for row in rows), Decimal("0.00"))
    return SubscriptionDetailOut(
        **_out(row, balances.get(item.subscription_id), paid, today_local()),
        payments=[
            PaymentRowOut(
                payment_id=entry.payment_id,
                amount=entry.amount,
                method=entry.method,
                note=entry.note,
                paid_at=entry.paid_at,
                created_at=entry.created_at,
                recorded_by_name=names[entry.recorded_by],
                correction_of=entry.correction_of,
                net_amount=net.get(entry.payment_id),
            )
            for entry in reversed(rows)
        ],
        notes=[
            NoteOut(
                note_id=note.note_id,
                note=note.note,
                created_at=note.created_at,
                created_by_name=names[note.created_by],
            )
            for note in notes
        ],
        renewal_discount_percent=item.renewal_discount_percent,
        renewal_price=item.renewal_price,
        renewal_requested=item.renewal_requested_at is not None,
        renews_subscription_id=item.renews_subscription_id,
        next_period=_next_period_out(session, item),
        member_last_method=repository.last_method(session, item.member_user_id),
        paid_marked_by_name=_user_name(session, item.paid_marked_by),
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


def _next_period_out(session: Session, item: Subscription) -> NextPeriodOut:
    plan = repository.get_plan(session, item.plan_id) if item.plan_id is not None else None
    period = next_period(item, plan)
    return NextPeriodOut(
        starts_on=period.starts_on,
        ends_on=period.ends_on,
        list_price=period.list_price,
        price=period.price,
    )


# --- Read interfaces for other modules ------------------------------------------------------------


def get_plan_name(session: Session, plan_id: int) -> str:
    plan = repository.get_plan(session, plan_id)
    if plan is None:
        raise NotFoundError(PLAN_NOT_FOUND)
    return plan.name


def get_member_history(
    session: Session, member_user_id: int, params: PageParams, kind: HistoryKind | None
) -> Page[HistoryEvent]:
    """The member's own timeline: no notes, price reasons or staff names."""
    return history.list_history(
        session, params, member_user_id=member_user_id, kind=kind, for_member=True
    )


def get_member_money(
    session: Session, subscription_ids: Collection[int]
) -> dict[int, MemberSubscriptionMoney]:
    """Plan, price and payments of these subscriptions. The caller passes the member's own."""
    today = today_local()
    rows = repository.payments_of(session, subscription_ids)
    result = {}
    for subscription_id in subscription_ids:
        item = repository.get_subscription(session, subscription_id)
        plan = repository.get_plan(session, item.plan_id) if item.plan_id is not None else None
        own = [row for row in rows if row.subscription_id == subscription_id]
        result[subscription_id] = MemberSubscriptionMoney(
            **payments.money_out(
                item,
                plan.name if plan else None,
                sum((row.amount for row in own), Decimal("0.00")),
                today,
            ),
            payments=[
                MemberPayment(paid_at=row.paid_at, amount=row.amount, method=row.method)
                for row in reversed(own)
            ],
            next_period=_next_period_out(session, item),
        )
    return result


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


def list_for_user(session: Session, member_user_id: int) -> list[Subscription]:
    """#178: every subscription of one member, closed ones too, oldest first."""
    return repository.subscriptions_of(session, member_user_id)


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
    rows = repository.report_rows(
        session,
        subscription_type=filters.subscription_type,
        payment_status=filters.payment_status,
        ends_from=filters.ends_from,
        ends_to=filters.ends_to,
    )
    today = today_local()
    result = [(item, member_name, _report_state(item, today)) for item, member_name in rows]
    if filters.state is not None:
        result = [entry for entry in result if entry[2] == filters.state]
    balances = repository.package_balances(
        session,
        [
            item.subscription_id
            for item, _, _ in result
            if item.subscription_type == SubscriptionType.PAKET
        ],
    )
    return [
        SubscriptionReportRow(
            subscription_id=item.subscription_id,
            member_name=member_name,
            subscription_type=item.subscription_type,
            facility_id=item.facility_id,
            starts_on=item.starts_on,
            ends_on=item.ends_on,
            remaining_hours=balances.get(item.subscription_id),
            state=state,
            payment_status=item.payment_status,
        )
        for item, member_name, state in result
    ]


def _report_state(item: Subscription, today: date) -> SubscriptionState:
    if item.status == SubscriptionStatus.KAPANDI:
        return SubscriptionState.KAPANDI
    period = _period(item, today)
    if period == SubscriptionPeriod.EK_SURE:
        return SubscriptionState.EK_SURE
    if period == SubscriptionPeriod.BITTI:
        return SubscriptionState.KAPANDI
    return SubscriptionState.AKTIF


def get_payment_status(session: Session, subscription_id: int) -> PaymentStatus:
    """Payment state of one subscription (P3-L2). Read-only; an unknown id raises NotFoundError."""
    return payments.get_payment_status(session, subscription_id)
