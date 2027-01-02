"""Closure -> automatic postponement, make-up right and alternative area (P3-Hi3, #132).

Owner: Hilana (hilananassar). Lives in the reservations module because `facilities` may not import
`reservations` (test_import_graph.py); this file calls the facilities, subscriptions and
notifications services, never the other way round (Kusai's note on #132).

One transaction (Kusai's flow on #132):
1. the closure is recorded through the facilities service;
2. `reservations.service.postpone_reservations` (P3-H1) sets the AKTIF reservations in the range
   to ERTELENDI, cancels their equipment requests and writes the audit row;
3. this file groups the result by member and gives each member one +1 hour make-up right (TELAFI)
   and one in-app notification;
4. one commit at the end; nothing is saved if any step fails.
A reservation already postponed or cancelled is not AKTIF, so a second overlapping closure gives no
second right. The alternative areas in the notification are areas of the same type that are open,
not closed and free at that time.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core import deletion
from app.core.models import User
from app.core.time import format_datetime, utc_now
from app.modules.facilities.facilities import service as facilities
from app.modules.notifications import service as notifications
from app.modules.reservations import service as reservations
from app.modules.reservations.models import Reservation, ReservationStatus
from app.modules.reservations.slots import is_working_slot
from app.modules.subscriptions import service as subscriptions

MAKEUP_HOURS = 1  # KAPSAM.md decision 3: +1 hour on the member's account
TITLE = "Randevunuz ertelendi"
MESSAGE_MAX = notifications.MESSAGE_MAX_LENGTH
REASON_MAX = 500
NAME_MAX = 60  # area names are cut in the message so it stays within 500 characters


def _used_closures(session: Session, closure_ids: Collection[int]) -> set[int]:
    """Closures that started, belong to a fault or a maintenance plan, or postponed something."""
    closure = facilities.FacilityClosure
    postponed = (
        select(Reservation.reservation_id)
        .where(
            Reservation.facility_id == closure.facility_id,
            Reservation.status == ReservationStatus.ERTELENDI,
            Reservation.starts_at < closure.ends_at,
            Reservation.ends_at > closure.starts_at,
        )
        .exists()
    )
    statement = select(closure.closure_id).where(
        closure.closure_id.in_(closure_ids),
        or_(
            closure.starts_at <= utc_now(),
            closure.fault_id.is_not(None),
            closure.plan_id.is_not(None),
            postponed,
        ),
    )
    return set(session.scalars(statement))


# Registered here because only this module knows the postponed reservations (#178).
deletion.register(
    deletion.Kind.CLOSURE,
    deletion.Rule(
        facilities.FacilityClosure, "facility_closure", name="reason", used=_used_closures
    ),
)


@dataclass(frozen=True)
class PostponementResult:
    closure_id: int
    postponed_reservation_ids: tuple[int, ...]
    notified_user_ids: tuple[int, ...]


def close_area(
    session: Session,
    actor: User,
    facility_id: int,
    starts_at: datetime,
    ends_at: datetime,
    reason: str,
    *,
    fault_id: int | None = None,
    plan_id: int | None = None,
) -> PostponementResult:
    """Record a closure and postpone the reservations inside it, then commit (one transaction)."""
    closure = facilities.create_closure(
        session,
        actor,
        facility_id,
        starts_at,
        ends_at,
        reason,
        fault_id=fault_id,
        plan_id=plan_id,
    )
    result = postpone_for_closure(
        session,
        actor,
        closure_id=closure.closure_id,
        facility_id=closure.facility_id,
        starts_at=closure.starts_at,
        ends_at=closure.ends_at,
        reason=closure.reason,
    )
    session.commit()
    return result


def postpone_for_closure(
    session: Session,
    actor: User,
    *,
    closure_id: int,
    facility_id: int,
    starts_at: datetime,
    ends_at: datetime,
    reason: str,
) -> PostponementResult:
    """Postpone the AKTIF reservations of the area that overlap [starts_at, ends_at) (naive UTC),
    then give each affected member one make-up right and one notification.

    Runs in the caller's transaction and never commits (reused by P3-Hi4 for a closed room).
    """
    postponed = reservations.postpone_reservations(
        session,
        facility_id=facility_id,
        starts_at=starts_at,
        ends_at=ends_at,
        reason=f"Alan kapatıldı: {reason}"[:REASON_MAX],
    )
    # Times for the message and the alternatives: read, never changed here.
    rows = {
        r.reservation_id: r for r in _reservations(session, [p.reservation_id for p in postponed])
    }

    area = facilities.get_facility(session, facility_id)
    by_member: dict[int, list[Reservation]] = {}
    for item in postponed:
        by_member.setdefault(item.member_user_id, []).append(rows[item.reservation_id])
    for member_user_id, own in by_member.items():
        first = own[0]
        # Acceptance criterion of #132: one make-up right and one notification per member.
        subscriptions.grant_credit(
            session,
            member_user_id,
            subscriptions.CreditMovementType.TELAFI,
            hours=MAKEUP_HOURS,
            reservation_id=first.reservation_id,
            note=f"Kapanış #{closure_id}",
        )
        alternatives = {
            r.reservation_id: alternative_area_names(session, area, r.starts_at, r.ends_at)
            for r in own
        }
        notifications.notify_user(
            session,
            member_user_id,
            TITLE,
            notification_message(area.name, own, alternatives),
            entity_type="reservation",
            entity_id=first.reservation_id,
        )
    return PostponementResult(
        closure_id=closure_id,
        postponed_reservation_ids=tuple(p.reservation_id for p in postponed),
        notified_user_ids=tuple(by_member),
    )


def _reservations(session: Session, reservation_ids: list[int]) -> list[Reservation]:
    if not reservation_ids:
        return []
    return list(
        session.scalars(select(Reservation).where(Reservation.reservation_id.in_(reservation_ids)))
    )


def alternative_area_names(
    session: Session, closed_area, starts_at: datetime, ends_at: datetime
) -> list[str]:
    """Other areas of the same type that are open (Kullanıma Açık), within their working hours at
    that time (the P3-H1 booking rule), not closed and free then."""
    return [
        candidate.name
        for candidate in facilities.list_available(session)
        if candidate.facility_id != closed_area.facility_id
        and candidate.area_type == closed_area.area_type
        and is_working_slot((starts_at, ends_at), candidate.opens_at, candidate.closes_at)
        and not facilities.is_closed(session, candidate.facility_id, starts_at, ends_at)
        and reservations.is_slot_free(session, candidate.facility_id, starts_at, ends_at)
    ]


def _short(name: str) -> str:
    return name if len(name) <= NAME_MAX else name[: NAME_MAX - 1] + "…"


def notification_message(
    area_name: str, own: list[Reservation], alternatives: dict[int, list[str]]
) -> str:
    """Turkish text (at most 500 characters): what was postponed, the make-up right and, for each
    reservation with one, the free alternative areas at the same time."""
    if len(own) == 1:
        head = (
            f"{_short(area_name)} alanı kapatıldığı için {format_datetime(own[0].starts_at)} "
            "randevunuz ertelendi."
        )
    else:
        head = f"{_short(area_name)} alanı kapatıldığı için {len(own)} randevunuz ertelendi."
    parts = [head, f"Hesabınıza {MAKEUP_HOURS} saat telafi hakkı tanımlandı."]
    for reservation in own:
        names = alternatives.get(reservation.reservation_id) or []
        if names:
            shown = ", ".join(_short(name) for name in names[:3])
            when = "Aynı saatte" if len(own) == 1 else format_datetime(reservation.starts_at)
            parts.append(f"{when} boş alan: {shown}.")
    message = " ".join(parts)
    return message if len(message) <= MESSAGE_MAX else message[: MESSAGE_MAX - 1] + "…"
