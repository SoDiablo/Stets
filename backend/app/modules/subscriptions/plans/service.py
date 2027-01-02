"""Subscription plans - the cards staff choose from (#175). Owner: Kusai.

A used plan is never deleted (#178): it becomes Pasif, or its offer period ends, and it is no longer
offered.
Subscriptions keep the price they were created with, so a change here never touches them.
"""

from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from app.core import audit, deletion
from app.core.audit import AuditAction
from app.core.errors import ConflictError, NotFoundError, ValidationFailedError
from app.core.models import User
from app.core.time import today_local, utc_now
from app.modules.subscriptions import repository
from app.modules.subscriptions.models import (
    AvailabilityKind,
    DurationKind,
    SubscriptionPlan,
    SubscriptionType,
)
from app.modules.subscriptions.periods import month_end
from app.modules.subscriptions.plans.schemas import PlanCreate, PlanOut, PlanUpdate, QuoteOut
from app.modules.subscriptions.pricing import period_price
from app.modules.subscriptions.schemas import (
    PACKAGE_HOURS_ONLY_FOR_PACKAGE,
    PACKAGE_HOURS_REQUIRED,
    PERIOD_ORDER,
)

ENTITY = "subscription_plan"
NOT_FOUND = "Abonelik planı bulunamadı."
NAME_TAKEN = "Bu adda bir plan zaten var."
CHOOSE_END = "Bu planda bitiş tarihini seçin."
OFFER_DATES = "Kartın gösterileceği ilk ve son günü seçin."
OFFER_ORDER = "Son gün ilk günden önce olamaz."
ORDER_MISMATCH = "Plan listesi değişti. Sayfayı yenileyip tekrar deneyin."


deletion.register(
    deletion.Kind.PLAN,
    deletion.Rule(
        SubscriptionPlan, ENTITY, creation=frozenset({AuditAction.SUBSCRIPTION_PLAN_CREATED})
    ),
)


def is_offered(plan: SubscriptionPlan, today: date) -> bool:
    return plan.is_active and (
        plan.availability_kind == AvailabilityKind.SURESIZ
        or plan.available_from <= today <= plan.available_until
    )


def _out(plan: SubscriptionPlan) -> PlanOut:
    values = {name: getattr(plan, name) for name in PlanOut.model_fields if name != "is_offered"}
    return PlanOut(**values, is_offered=is_offered(plan, today_local()))


def list_plans(session: Session, *, offered: bool = False) -> list[PlanOut]:
    """Every plan in the order of the page; `offered` keeps those that can be assigned today."""
    plans = [_out(plan) for plan in repository.plans(session)]
    return [plan for plan in plans if plan.is_offered] if offered else plans


def _checked(subscription_type: SubscriptionType, values: dict[str, Any]) -> dict[str, Any]:
    """The rules between the fields; fills in the offer period."""
    if subscription_type == SubscriptionType.PAKET and values["package_hours"] is None:
        raise ValidationFailedError({"package_hours": PACKAGE_HOURS_REQUIRED})
    if subscription_type != SubscriptionType.PAKET and values["package_hours"] is not None:
        raise ValidationFailedError({"package_hours": PACKAGE_HOURS_ONLY_FOR_PACKAGE})
    kind = values["availability_kind"]
    if kind == AvailabilityKind.SURESIZ:
        return values | {"available_from": None, "available_until": None}
    first = values["available_from"]
    if kind == AvailabilityKind.BIR_AY:
        first = first or today_local()
        return values | {"available_from": first, "available_until": month_end(first)}
    last = values["available_until"]
    if first is None or last is None:
        field = "available_from" if first is None else "available_until"
        raise ValidationFailedError({field: OFFER_DATES})
    if last < first:
        raise ValidationFailedError({"available_until": OFFER_ORDER})
    return values


def _ensure_name_free(session: Session, name: str, plan_id: int | None = None) -> None:
    other = repository.plan_by_name(session, name)
    if other is not None and other.plan_id != plan_id:
        raise ValidationFailedError({"name": NAME_TAKEN})


def create_plan(session: Session, actor: User, data: PlanCreate) -> PlanOut:
    """A new plan at the end of the list."""
    values = _checked(data.subscription_type, data.model_dump())
    values["description"] = values["description"] or None
    _ensure_name_free(session, data.name)
    last = max((plan.sort_order for plan in repository.plans(session)), default=0)
    plan = repository.add_row(
        session,
        SubscriptionPlan(
            **values, sort_order=last + 1, created_by=actor.user_id, created_at=utc_now()
        ),
    )
    audit.log(
        session, actor.user_id, AuditAction.SUBSCRIPTION_PLAN_CREATED, ENTITY, plan.plan_id, values
    )
    session.commit()
    return _out(plan)


def _locked(session: Session, plan_id: int) -> SubscriptionPlan:
    plan = repository.get_plan(session, plan_id, for_update=True)
    if plan is None:
        raise NotFoundError(NOT_FOUND)
    return plan


def update_plan(session: Session, actor: User, plan_id: int, data: PlanUpdate) -> PlanOut:
    """Change the sent fields; the audit row keeps the old and the new values (price included)."""
    plan = _locked(session, plan_id)
    current = {name: getattr(plan, name) for name in PlanUpdate.model_fields}
    sent = data.model_dump(exclude_unset=True)
    if "description" in sent:
        sent["description"] = sent["description"] or None
    if "name" in sent:
        _ensure_name_free(session, sent["name"], plan_id)
    values = _checked(plan.subscription_type, current | sent)
    changes = {
        name: {"old": current[name], "new": value}
        for name, value in values.items()
        if current[name] != value
    }
    if changes:
        for name, change in changes.items():
            setattr(plan, name, change["new"])
        plan.updated_by, plan.updated_at = actor.user_id, utc_now()
        audit.log(
            session,
            actor.user_id,
            AuditAction.SUBSCRIPTION_PLAN_UPDATED,
            ENTITY,
            plan_id,
            {"name": plan.name, "changes": changes},
        )
        session.commit()
    return _out(plan)


def reorder(session: Session, actor: User, plan_ids: list[int]) -> list[PlanOut]:
    """Save the order of all plans at once."""
    plans = {plan.plan_id: plan for plan in repository.plans(session)}
    if sorted(plan_ids) != sorted(plans):
        raise ConflictError(ORDER_MISMATCH)
    for position, plan_id in enumerate(plan_ids, start=1):
        plans[plan_id].sort_order = position
    audit.log(
        session,
        actor.user_id,
        AuditAction.SUBSCRIPTION_PLAN_UPDATED,
        ENTITY,
        None,
        {"order": [plans[plan_id].name for plan_id in plan_ids]},
    )
    session.commit()
    return list_plans(session)


def quote(session: Session, plan_id: int, starts_on: date, ends_on: date | None) -> QuoteOut:
    """The end of a monthly plan (unless staff chose another one) and the list price."""
    plan = repository.get_plan(session, plan_id)
    if plan is None:
        raise NotFoundError(NOT_FOUND)
    if ends_on is None:
        if plan.duration_kind != DurationKind.AYLIK:
            raise ValidationFailedError({"ends_on": CHOOSE_END})
        ends_on = month_end(starts_on)
    if ends_on < starts_on:
        raise ValidationFailedError({"ends_on": PERIOD_ORDER})
    return QuoteOut(
        starts_on=starts_on,
        ends_on=ends_on,
        days=(ends_on - starts_on).days + 1,
        list_price=period_price(plan, starts_on, ends_on),
    )
