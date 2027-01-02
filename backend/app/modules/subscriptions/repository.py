"""Subscriptions and hour credits — database access. Owner: Lina (P3-L1).

Queries only, no business rules. Only this module's services import it.
Nothing is deleted: credit balances are the sum of the insert-only `credit_movements` rows.

`locking=True` turns a read into a locking read (SELECT ... FOR SHARE). Under MySQL's REPEATABLE
READ a plain SELECT reads the transaction's snapshot, which can be older than a credit change
another request committed while this one waited; a locking read always sees the latest committed
rows. The credit functions use it after taking the member lock.
"""

from collections.abc import Collection, Sequence
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import Row, Select, case, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.core.audit import AuditAction
from app.core.models import AuditLog, User
from app.core.security import normalize_email
from app.modules.subscriptions.models import (
    CreditMovement,
    CreditMovementType,
    CreditPool,
    PaymentMethod,
    PaymentStatus,
    Subscription,
    SubscriptionNote,
    SubscriptionPayment,
    SubscriptionPlan,
    SubscriptionStatus,
    SubscriptionType,
)

Member = aliased(User, name="member")
Creator = aliased(User, name="creator")

# Staff list (GET /subscriptions): allowed `sort` keys.
SORT_FIELDS = {
    "created_at": Subscription.created_at,
    "starts_on": Subscription.starts_on,
    "ends_on": Subscription.ends_on,
    "member_name": Member.full_name,
}


def _maybe_locked(statement: Select, locking: bool) -> Select:
    return statement.with_for_update(read=True) if locking else statement


# --- Staff list and detail -------------------------------------------------------------------


def _with_names() -> Select[Any]:
    """Subscription rows with the member's name and e-mail, the creator's name and the plan."""
    return (
        select(
            Subscription, Member.full_name, Member.email, Creator.full_name, SubscriptionPlan.name
        )
        .outerjoin(SubscriptionPlan, SubscriptionPlan.plan_id == Subscription.plan_id)
        .join(Member, Member.user_id == Subscription.member_user_id)
        .join(Creator, Creator.user_id == Subscription.created_by)
    )


def subscriptions_query(
    *,
    q: str | None = None,
    member_user_id: int | None = None,
    subscription_type: SubscriptionType | None = None,
    status: SubscriptionStatus | None = None,
    payment_status: PaymentStatus | None = None,
) -> Select[Any]:
    """Filtered staff list (without order). The name search uses the column's turkish_ci
    collation; e-mail addresses are stored lower-case (same as the users list)."""
    statement = _with_names()
    term = (q or "").strip()
    if term:
        statement = statement.where(
            or_(
                Member.full_name.contains(term, autoescape=True),
                Member.email.contains(normalize_email(term), autoescape=True),
            )
        )
    if member_user_id is not None:
        statement = statement.where(Subscription.member_user_id == member_user_id)
    if subscription_type is not None:
        statement = statement.where(Subscription.subscription_type == subscription_type)
    if status is not None:
        statement = statement.where(Subscription.status == status)
    if payment_status is not None:
        statement = statement.where(Subscription.payment_status == payment_status)
    return statement


def subscription_with_names(session: Session, subscription_id: int) -> Row[Any] | None:
    return session.execute(
        _with_names().where(Subscription.subscription_id == subscription_id)
    ).first()


def subscription_movements(session: Session, subscription_id: int) -> list[Row[Any]]:
    """One package's credit movements with the name of whoever wrote them (None: the system),
    newest first."""
    statement = (
        select(CreditMovement, User.full_name)
        .outerjoin(User, User.user_id == CreditMovement.created_by)
        .where(CreditMovement.subscription_id == subscription_id)
        .order_by(CreditMovement.movement_id.desc())
    )
    return list(session.execute(statement).all())


def get_user(session: Session, user_id: int, *, for_update: bool = False) -> User | None:
    """The member's account (core table). `for_update` locks the row until the transaction ends;
    the credit functions use it to handle one member's credit at a time (same pattern as the
    access module's entry check). Only the `users` row is locked (FOR UPDATE OF users): the
    eager-loaded `roles` row is shared by every member, and locking it would make two members'
    bookings wait for each other (same form as reservations/repository.get_user)."""
    return session.get(
        User, user_id, with_for_update={"of": User} if for_update else None, populate_existing=True
    )


def get_subscription(
    session: Session, subscription_id: int, *, for_update: bool = False
) -> Subscription | None:
    """One subscription; `for_update` locks its row and reloads it (P3-L3 renewal). The model
    has no joined relations, so only that row is locked."""
    return session.get(
        Subscription, subscription_id, with_for_update=for_update, populate_existing=for_update
    )


def renewal_of(session: Session, subscription_id: int) -> int | None:
    """The id of the period that renews this one, if any (renews_subscription_id is UNIQUE)."""
    return session.scalar(
        select(Subscription.subscription_id).where(
            Subscription.renews_subscription_id == subscription_id
        )
    )


def add_subscription(session: Session, subscription: Subscription) -> Subscription:
    session.add(subscription)
    session.flush()
    session.refresh(subscription)
    return subscription


def add_movement(session: Session, movement: CreditMovement) -> CreditMovement:
    session.add(movement)
    session.flush()
    return movement


def subscriptions_of(session: Session, member_user_id: int) -> list[Subscription]:
    statement = select(Subscription).where(Subscription.member_user_id == member_user_id)
    return list(session.scalars(statement.order_by(Subscription.subscription_id)))


def active_subscriptions(
    session: Session, member_user_id: int, *, locking: bool = False
) -> list[Subscription]:
    """The member's AKTIF subscriptions, earliest `ends_on` first (then oldest first)."""
    statement = (
        select(Subscription)
        .where(
            Subscription.member_user_id == member_user_id,
            Subscription.status == SubscriptionStatus.AKTIF,
        )
        .order_by(Subscription.ends_on, Subscription.subscription_id)
    )
    return list(session.scalars(_maybe_locked(statement, locking)))


def active_packages(
    session: Session, member_user_id: int, *, locking: bool = False
) -> list[Subscription]:
    return [
        item
        for item in active_subscriptions(session, member_user_id, locking=locking)
        if item.subscription_type == SubscriptionType.PAKET
    ]


def makeup_balance(session: Session, member_user_id: int, *, locking: bool = False) -> int:
    """Sum of the member's TELAFI pool."""
    statement = select(CreditMovement.hours).where(
        CreditMovement.member_user_id == member_user_id,
        CreditMovement.pool == CreditPool.TELAFI,
    )
    return sum(session.scalars(_maybe_locked(statement, locking)))


def package_balances(
    session: Session, subscription_ids: list[int], *, locking: bool = False
) -> dict[int, int]:
    """Sum of each package subscription's PAKET pool (0 for a package without movements)."""
    balances = dict.fromkeys(subscription_ids, 0)
    if not subscription_ids:
        return balances
    statement = select(CreditMovement.subscription_id, CreditMovement.hours).where(
        CreditMovement.pool == CreditPool.PAKET,
        CreditMovement.subscription_id.in_(subscription_ids),
    )
    for subscription_id, hours in session.execute(_maybe_locked(statement, locking)):
        balances[subscription_id] += hours
    return balances


def usage_by_reservation(
    session: Session, reservation_id: int, *, locking: bool = False
) -> list[CreditMovement]:
    """KULLANIM and IADE movements linked to one reservation (any member), oldest first."""
    statement = (
        select(CreditMovement)
        .where(
            CreditMovement.reservation_id == reservation_id,
            CreditMovement.movement_type.in_(
                [CreditMovementType.KULLANIM, CreditMovementType.IADE]
            ),
        )
        .order_by(CreditMovement.movement_id)
    )
    return list(session.scalars(_maybe_locked(statement, locking)))


def report_rows(
    session: Session,
    *,
    subscription_type: SubscriptionType | None,
    payment_status: PaymentStatus | None,
    ends_from: date | None,
    ends_to: date | None,
) -> list[Row[Any]]:
    """Subscriptions with the member's name for the Abonelikler report, earliest ends_on first,
    then the lowest id. The date state is filtered by the service (it depends on today)."""
    statement = select(Subscription, Member.full_name).join(
        Member, Member.user_id == Subscription.member_user_id
    )
    if subscription_type is not None:
        statement = statement.where(Subscription.subscription_type == subscription_type)
    if payment_status is not None:
        statement = statement.where(Subscription.payment_status == payment_status)
    if ends_from is not None:
        statement = statement.where(Subscription.ends_on >= ends_from)
    if ends_to is not None:
        statement = statement.where(Subscription.ends_on <= ends_to)
    statement = statement.order_by(Subscription.ends_on, Subscription.subscription_id)
    return list(session.execute(statement).all())


def reservation_usage(
    session: Session, member_user_id: int, reservation_id: int, *, locking: bool = False
) -> list[CreditMovement]:
    """What one reservation used and got back: the member's KULLANIM and IADE movements linked to
    it, oldest first. A TELAFI grant linked to the same reservation (a make-up right after a
    postponement, P3-Hi3) is a new right, not a refund, so it is not part of the usage."""
    statement = (
        select(CreditMovement)
        .where(
            CreditMovement.member_user_id == member_user_id,
            CreditMovement.reservation_id == reservation_id,
            CreditMovement.movement_type.in_(
                [CreditMovementType.KULLANIM, CreditMovementType.IADE]
            ),
        )
        .order_by(CreditMovement.movement_id)
    )
    return list(session.scalars(_maybe_locked(statement, locking)))


# --- Plans (#175) ---------------------------------------------------------------------------------


def plans(session: Session) -> list[SubscriptionPlan]:
    return list(
        session.scalars(
            select(SubscriptionPlan).order_by(SubscriptionPlan.sort_order, SubscriptionPlan.plan_id)
        )
    )


def get_plan(
    session: Session, plan_id: int, *, for_update: bool = False
) -> SubscriptionPlan | None:
    return session.get(
        SubscriptionPlan, plan_id, with_for_update=for_update, populate_existing=for_update
    )


def plan_by_name(session: Session, name: str) -> SubscriptionPlan | None:
    return session.scalar(select(SubscriptionPlan).where(SubscriptionPlan.name == name))


def plan_names(session: Session, plan_ids: Collection[int]) -> dict[int, str]:
    statement = select(SubscriptionPlan.plan_id, SubscriptionPlan.name).where(
        SubscriptionPlan.plan_id.in_(plan_ids)
    )
    return dict(session.execute(statement).tuples().all()) if plan_ids else {}


def overlapping(
    session: Session,
    member_user_id: int,
    subscription_type: SubscriptionType,
    starts_on: date,
    ends_on: date,
) -> list[Subscription]:
    """The member's open subscriptions of this type that share a day with the period. A locking
    read: the caller holds the member lock."""
    return [
        item
        for item in active_subscriptions(session, member_user_id, locking=True)
        if item.subscription_type == subscription_type
        and item.starts_on <= ends_on
        and item.ends_on >= starts_on
    ]


# --- Payments and notes (#175) --------------------------------------------------------------------


def payments_of(
    session: Session, subscription_ids: Collection[int], *, locking: bool = False
) -> list[SubscriptionPayment]:
    """Payments and corrections, oldest first."""
    if not subscription_ids:
        return []
    statement = (
        select(SubscriptionPayment)
        .where(SubscriptionPayment.subscription_id.in_(subscription_ids))
        .order_by(SubscriptionPayment.payment_id)
    )
    return list(session.scalars(_maybe_locked(statement, locking)))


def paid_totals(session: Session, subscription_ids: Collection[int]) -> dict[int, Decimal]:
    if not subscription_ids:
        return {}
    statement = (
        select(SubscriptionPayment.subscription_id, func.sum(SubscriptionPayment.amount))
        .where(SubscriptionPayment.subscription_id.in_(subscription_ids))
        .group_by(SubscriptionPayment.subscription_id)
    )
    return dict(session.execute(statement).tuples().all())


def last_method(session: Session, member_user_id: int) -> PaymentMethod | None:
    return session.scalar(
        select(SubscriptionPayment.method)
        .join(Subscription, Subscription.subscription_id == SubscriptionPayment.subscription_id)
        .where(
            Subscription.member_user_id == member_user_id,
            SubscriptionPayment.correction_of.is_(None),
        )
        .order_by(SubscriptionPayment.payment_id.desc())
        .limit(1)
    )


def notes_of(session: Session, subscription_ids: Collection[int]) -> list[SubscriptionNote]:
    """Newest first."""
    if not subscription_ids:
        return []
    return list(
        session.scalars(
            select(SubscriptionNote)
            .where(SubscriptionNote.subscription_id.in_(subscription_ids))
            .order_by(SubscriptionNote.note_id.desc())
        )
    )


def add_row[RowT: (SubscriptionPayment, SubscriptionNote, SubscriptionPlan)](
    session: Session, row: RowT
) -> RowT:
    session.add(row)
    session.flush()
    session.refresh(row)
    return row


def user_names(session: Session, user_ids: Collection[int | None]) -> dict[int, str]:
    ids = {user_id for user_id in user_ids if user_id is not None}
    if not ids:
        return {}
    statement = select(User.user_id, User.full_name).where(User.user_id.in_(ids))
    return dict(session.execute(statement).tuples().all())


def collected(session: Session, start: datetime, end: datetime) -> Decimal:
    """Money received from `start` up to `end` (naive UTC). A correction counts on the day of the
    payment it corrects."""
    return session.scalar(
        select(func.coalesce(func.sum(SubscriptionPayment.amount), 0)).where(
            SubscriptionPayment.paid_at >= start, SubscriptionPayment.paid_at < end
        )
    )


_paid = (
    select(
        SubscriptionPayment.subscription_id.label("subscription_id"),
        func.sum(SubscriptionPayment.amount).label("paid"),
    )
    .group_by(SubscriptionPayment.subscription_id)
    .subquery()
)
PAID = func.coalesce(_paid.c.paid, 0)


def payment_overview_query(late_before: date) -> Select[Any]:
    """(Subscription, member name, phone, e-mail, plan name, paid total, rank), without filters.
    rank: 0 late, 1 partly paid, 2 nothing paid, 3 paid, 4 closed with a debt. Late: not paid and
    started before `late_before`."""
    unpaid = Subscription.payment_status == PaymentStatus.ODEME_BEKLENIYOR
    rank = case(
        (~unpaid, 3),
        (Subscription.status == SubscriptionStatus.KAPANDI, 4),
        (Subscription.starts_on < late_before, 0),
        (PAID > 0, 1),
        else_=2,
    ).label("payment_rank")
    return (
        select(
            Subscription,
            Member.full_name,
            Member.phone,
            Member.email,
            SubscriptionPlan.name,
            PAID.label("paid_total"),
            rank,
        )
        .join(Member, Member.user_id == Subscription.member_user_id)
        .outerjoin(SubscriptionPlan, SubscriptionPlan.plan_id == Subscription.plan_id)
        .outerjoin(_paid, _paid.c.subscription_id == Subscription.subscription_id)
        # Late ones first, the longest delay on top; paid ones newest first.
        .order_by(
            rank,
            case((rank < 3, Subscription.starts_on)),
            Subscription.starts_on.desc(),
            Subscription.subscription_id.desc(),
        )
    )


def member_search(term: str):
    return or_(
        Member.full_name.contains(term, autoescape=True),
        Member.email.contains(normalize_email(term), autoescape=True),
        Member.phone.contains(term, autoescape=True),
    )


def open_debt(session: Session, late_before: date) -> tuple[Decimal, int]:
    """(what the open subscriptions still owe, how many of them are late)."""
    statement = (
        select(
            func.coalesce(func.sum(Subscription.price - PAID), 0),
            func.coalesce(func.sum(case((Subscription.starts_on < late_before, 1), else_=0)), 0),
        )
        .select_from(Subscription)
        .outerjoin(_paid, _paid.c.subscription_id == Subscription.subscription_id)
        .where(
            Subscription.status == SubscriptionStatus.AKTIF,
            Subscription.payment_status == PaymentStatus.ODEME_BEKLENIYOR,
        )
    )
    debt, late = session.execute(statement).one()
    return debt, int(late)


def all_payments(
    session: Session,
) -> Sequence[Row[tuple[datetime, PaymentMethod, Decimal]]]:
    """(paid_at, method, amount) of every payment and correction."""
    return session.execute(
        select(SubscriptionPayment.paid_at, SubscriptionPayment.method, SubscriptionPayment.amount)
    ).all()


def open_debt_by_start(session: Session) -> Sequence[Row[tuple[date, Decimal]]]:
    """(first day, what is still owed) of every open unpaid subscription, as in `open_debt`."""
    return session.execute(
        select(Subscription.starts_on, Subscription.price - PAID)
        .outerjoin(_paid, _paid.c.subscription_id == Subscription.subscription_id)
        .where(
            Subscription.status == SubscriptionStatus.AKTIF,
            Subscription.payment_status == PaymentStatus.ODEME_BEKLENIYOR,
            Subscription.price.is_not(None),
        )
    ).all()


# --- History (#175) -------------------------------------------------------------------------------


def subscriptions_by(
    session: Session, *, subscription_id: int | None, member_user_id: int | None
) -> list[Subscription]:
    statement = select(Subscription)
    if subscription_id is not None:
        statement = statement.where(Subscription.subscription_id == subscription_id)
    if member_user_id is not None:
        statement = statement.where(Subscription.member_user_id == member_user_id)
    return list(session.scalars(statement))


def audit_entries(session: Session, subscription_ids: Collection[int]) -> list[AuditLog]:
    if not subscription_ids:
        return []
    return list(
        session.scalars(
            select(AuditLog)
            .where(AuditLog.entity_id.in_(subscription_ids), AuditLog.entity_type == "subscription")
            .order_by(AuditLog.audit_id)
        )
    )


def has_audit(session: Session, subscription_id: int, action: AuditAction) -> bool:
    """A locking read: sees what another run committed while this one waited for the row lock."""
    return (
        session.scalar(
            select(AuditLog.audit_id)
            .where(
                AuditLog.entity_id == subscription_id,
                AuditLog.entity_type == "subscription",
                AuditLog.action == action.value,
            )
            .limit(1)
            .with_for_update(read=True)
        )
        is not None
    )


def credit_movements(
    session: Session, member_user_id: int, subscription_id: int | None
) -> list[CreditMovement]:
    """Hour movements of one package, or all of the member's with the make-up hours."""
    statement = select(CreditMovement).where(CreditMovement.member_user_id == member_user_id)
    if subscription_id is not None:
        statement = statement.where(CreditMovement.subscription_id == subscription_id)
    return list(session.scalars(statement.order_by(CreditMovement.movement_id)))
