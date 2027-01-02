"""The "Geçmiş" timeline of a subscription or a member (#175). Owner: Kusai.

Nothing is stored for it: the lines are built from the audit entries, payments, notes and hour
movements. This module may not read reservations, so app/main.py registers the function that
names them ("Tenis Kortu, 05.01.2027 18:00").
"""

from collections.abc import Callable, Collection, Iterator
from datetime import UTC, datetime, time, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from app.core.audit import AuditAction
from app.core.errors import NotFoundError, ValidationFailedError
from app.core.models import AuditLog
from app.core.money import format_money
from app.core.pagination import Page, PageParams
from app.core.time import local_timezone, utc_now
from app.modules.subscriptions import repository
from app.modules.subscriptions.jobs import TYPE_LABELS
from app.modules.subscriptions.management.schemas import HistoryEvent, HistoryKind
from app.modules.subscriptions.models import CreditMovement, CreditMovementType, Subscription
from app.modules.subscriptions.payments.service import METHOD_LABELS, SUBSCRIPTION_NOT_FOUND

ONE_OF = "Bir abonelik veya bir üye seçin."

ReservationNames = Callable[[Session, Collection[int]], dict[int, str]]
_reservation_names: ReservationNames | None = None


def register_reservation_names(handler: ReservationNames) -> None:
    """Called once by app/main.py."""
    global _reservation_names
    _reservation_names = handler


def _money(value: Any) -> str:
    return format_money(Decimal(str(value)))


def _percent(value: Any) -> str:
    return f"%{Decimal(str(value)).normalize():f}".replace(".", ",")


def _price_text(details: dict, *, for_member: bool) -> str:
    """` (liste 1.000,00 TL, %10 indirim, 900,00 TL)`; empty without a price."""
    if details.get("price") is None:
        return ""
    parts = []
    if details.get("discount_percent"):
        parts += [f"liste {_money(details['list_price'])}"]
        parts += [f"{_percent(details['discount_percent'])} indirim"]
    elif details.get("custom_price") is not None and details.get("list_price") is not None:
        parts += [f"liste {_money(details['list_price'])}", "özel fiyat"]
    parts.append(_money(details["price"]))
    if details.get("price_reason") and not for_member:
        parts.append(details["price_reason"])
    return f" ({', '.join(parts)})"


def _change_text(details: dict, *, for_member: bool) -> str:
    changes = details["changes"]
    lines = []
    if "price" in changes:
        old, new = changes["price"]["old"], changes["price"]["new"]
        before = f"{_money(old)} → " if old is not None else ""
        lines.append(f"Fiyat değişti: {before}{_money(new)}")
    discount = (changes.get("renewal_discount_percent") or {}).get("new")
    price = (changes.get("renewal_price") or {}).get("new")
    if "renewal_discount_percent" in changes or "renewal_price" in changes:
        value = (
            _money(price)
            if price is not None
            else f"{_percent(discount)} indirim"
            if discount is not None
            else "plan fiyatı"
        )
        lines.append(f"Yenileme fiyatı: {value}")
    text = "; ".join(lines) or "Fiyat kuralı değişti"
    reason = details.get("reason")
    return f"{text} ({reason})" if reason and not for_member else text


def _audit_text(entry: AuditLog, name: str, *, for_member: bool) -> str | None:
    """The line of an audit entry; None for those that payments and notes already show."""
    details = entry.details or {}
    match entry.action:
        case AuditAction.SUBSCRIPTION_CREATED:
            return f"{name} aboneliği tanımlandı{_price_text(details, for_member=for_member)}"
        case AuditAction.SUBSCRIPTION_PRICE_CHANGED:
            return _change_text(details, for_member=for_member)
        case AuditAction.SUBSCRIPTION_RENEWAL_REQUESTED:
            return "Yenileme talebi alındı, yeni dönem hazırlandı"
        case AuditAction.SUBSCRIPTION_CLOSED:
            verb = "kapandı" if entry.user_id is None else "sonlandırıldı"
            return f"Abonelik {verb} ({details.get('reason', '').rstrip('.')})"
    return None


def _payment_text(row, *, for_member: bool) -> str:
    amount = f"{format_money(row.amount)} ({METHOD_LABELS[row.method]})"
    if row.correction_of is not None:
        reason = "" if for_member else f", {row.note}"
        return f"Ödeme düzeltildi: {format_money(row.amount)}{reason}"
    note = f", {row.note}" if row.note and not for_member else ""
    return f"Ödeme alındı: {amount}{note}"


def _hours_text(movement: CreditMovement, names: dict[int, str]) -> str:
    amount = f"{abs(movement.hours)} saat"
    where = names.get(movement.reservation_id or 0)
    place = f" ({where})" if where else ""
    match movement.movement_type:
        case CreditMovementType.PAKET:
            return f"{amount} paket tanımlandı"
        case CreditMovementType.KULLANIM:
            kind = " telafi hakkı" if movement.subscription_id is None else ""
            return f"{amount}{kind} kullanıldı{place}"
        case CreditMovementType.IADE:
            return f"{amount} iade edildi{place}"
    return f"{amount} telafi hakkı{f' ({movement.note})' if movement.note else place}"


def _events(
    session: Session, items: list[Subscription], member_user_id: int | None, *, for_member: bool
) -> Iterator[tuple[datetime, HistoryKind, str, int | None, int | None]]:
    """(when, kind, text, who, subscription) in the order they were written."""
    by_id = {item.subscription_id: item for item in items}
    plans = repository.plan_names(session, {item.plan_id for item in items if item.plan_id})
    names = {key: plan_title(item, plans) for key, item in by_id.items()}

    for entry in repository.audit_entries(session, by_id):
        text = _audit_text(entry, names[entry.entity_id], for_member=for_member)
        if text is not None:
            yield entry.created_at, HistoryKind.DEGISIKLIK, text, entry.user_id, entry.entity_id
        elif entry.action == AuditAction.SUBSCRIPTION_PAYMENT_MARKED:
            yield (
                entry.created_at,
                HistoryKind.ODEME,
                "Ödendi olarak işaretlendi",
                entry.user_id,
                entry.entity_id,
            )
        elif entry.action == AuditAction.SUBSCRIPTION_PAYMENT_LATE:
            rest = _money((entry.details or {}).get("remaining", 0))
            yield (
                entry.created_at,
                HistoryKind.ODEME,
                f"Ödeme gecikti, kalan {rest}",
                None,
                entry.entity_id,
            )
    for row in repository.payments_of(session, by_id):
        text = _payment_text(row, for_member=for_member)
        yield row.created_at, HistoryKind.ODEME, text, row.recorded_by, row.subscription_id
    if not for_member:
        for note in reversed(repository.notes_of(session, by_id)):
            yield (
                note.created_at,
                HistoryKind.NOT,
                f"Not eklendi: {note.note}",
                note.created_by,
                note.subscription_id,
            )

    owner = member_user_id or items[0].member_user_id
    only = None if member_user_id is not None else items[0].subscription_id
    movements = repository.credit_movements(session, owner, only)
    used = {row.reservation_id for row in movements if row.reservation_id is not None}
    labels = _reservation_names(session, used) if _reservation_names and used else {}
    for row in movements:
        yield (
            row.created_at,
            HistoryKind.SAAT,
            _hours_text(row, labels),
            row.created_by,
            row.subscription_id,
        )

    now = utc_now()
    for key, item in by_id.items():
        if item.renewal_notified_at is not None:
            yield (
                item.renewal_notified_at,
                HistoryKind.DEGISIKLIK,
                "Yenileme hatırlatması gönderildi",
                None,
                key,
            )
        grace = datetime.combine(item.ends_on + timedelta(days=1), time(), local_timezone())
        grace_at = grace.astimezone(UTC).replace(tzinfo=None)
        if (
            item.grace_days
            and grace_at <= now
            and not (item.closed_at is not None and item.closed_at < grace_at)
        ):
            yield grace_at, HistoryKind.DEGISIKLIK, "Ek süre başladı", None, key


def plan_title(item: Subscription, plans: dict[int, str]) -> str:
    return plans.get(item.plan_id or 0) or TYPE_LABELS[item.subscription_type]


def list_history(
    session: Session,
    params: PageParams,
    *,
    subscription_id: int | None = None,
    member_user_id: int | None = None,
    kind: HistoryKind | None = None,
    for_member: bool = False,
) -> Page[HistoryEvent]:
    """Newest first. `for_member`: the member's own view, without notes, reasons and staff names.

    shortcut: one member's events are sorted in memory; page in SQL when members have thousands.
    """
    if (subscription_id is None) == (member_user_id is None):
        raise ValidationFailedError({"subscription_id": ONE_OF}, ONE_OF)
    items = repository.subscriptions_by(
        session, subscription_id=subscription_id, member_user_id=member_user_id
    )
    if subscription_id is not None and not items:
        raise NotFoundError(SUBSCRIPTION_NOT_FOUND)
    events = [
        event
        for event in _events(session, items, member_user_id, for_member=for_member)
        if kind is None or event[1] == kind
    ]
    # Equal seconds keep the order they were written in, so the later one is still on top.
    events = sorted(events, key=lambda event: event[0])[::-1]
    shown = events[params.offset : params.offset + params.page_size]
    actors = {} if for_member else repository.user_names(session, {event[3] for event in shown})
    plans = repository.plan_names(session, {item.plan_id for item in items if item.plan_id})
    titles = {item.subscription_id: plan_title(item, plans) for item in items}
    return Page[HistoryEvent](
        items=[
            HistoryEvent(
                at=at,
                kind=event_kind,
                text=text,
                actor=actors.get(actor or 0),
                subscription_id=key,
                subscription_name=titles.get(key or 0),
            )
            for at, event_kind, text, actor, key in shown
        ],
        total=len(events),
        page=params.page,
        page_size=params.page_size,
    )
