"""Büyük changing-room fault -> notify or postpone (P3-Hi4, #133, rules approved by Kusai).

Owner: Hilana (hilananassar). Lives in the reservations module for the same reason as
postponement.py: `facilities` may not import `reservations` (test_import_graph.py). The faults
service calls `handle_closed_room` through the handler app/main.py registers, inside the fault
report's transaction and before its commit; nothing here commits.

Only when the report has just closed the room (ACIK -> ARIZALI, the room stays ARIZALI):
- another open changing room of the same sport area exists -> nothing is postponed; every active
  Yönetici and Teknik Personel, and every member with an AKTIF reservation of the sport area for
  the rest of today (Europe/Istanbul), gets one notification naming the rooms to use;
- none -> the sport area is closed from now until the end of today (Istanbul) and the #132
  workflow postpones the reservations in it (one make-up right and one notification per member).
"""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import Role, RoleName, User
from app.core.time import today_local, utc_now
from app.modules.facilities.facilities import service as facilities
from app.modules.facilities.faults.service import ClosedRoom
from app.modules.notifications import service as notifications
from app.modules.reservations import postponement, repository
from app.modules.reservations.slots import local_to_utc

TITLE = "Soyunma odası kapatıldı"
NAME_MAX = 60
MESSAGE_MAX = notifications.MESSAGE_MAX_LENGTH
STAFF_ROLES = (RoleName.YONETICI, RoleName.TEKNIK_PERSONEL)


def handle_closed_room(session: Session, actor: User, event: ClosedRoom) -> int | None:
    """Run after a Büyük fault closed a changing room. Returns how many reservations were
    postponed (the sport area was closed), or None when an alternative room exists."""
    now = utc_now()
    end_of_today = local_to_utc(today_local() + timedelta(days=1))
    if event.alternative_room_names:
        _notify_alternatives(session, event, now, end_of_today)
        return None
    closure = facilities.create_closure(
        session,
        actor,
        event.sport_area_id,
        now,
        end_of_today,
        f"Soyunma odası arızası: {event.room_name}"[: postponement.REASON_MAX],
        fault_id=event.fault_id,
    )
    result = postponement.postpone_for_closure(
        session,
        actor,
        closure_id=closure.closure_id,
        facility_id=closure.facility_id,
        starts_at=closure.starts_at,
        ends_at=closure.ends_at,
        reason=closure.reason,
    )
    return len(result.postponed_reservation_ids)


def _notify_alternatives(session: Session, event: ClosedRoom, now, end_of_today) -> None:
    area = facilities.get_facility(session, event.sport_area_id)
    rooms = ", ".join(_short(name) for name in event.alternative_room_names)
    place = f"{_short(area.name)} alanındaki {_short(event.room_name)} soyunma odası"
    # One notification per person: staff and members are different accounts, and a member with
    # several reservations today is told once.
    members: dict[int, int] = {}
    for row in repository.active_overlapping(session, event.sport_area_id, now, end_of_today):
        members.setdefault(row.member_user_id, row.reservation_id)
    for user_id in _staff_user_ids(session):
        notifications.notify_user(
            session,
            user_id,
            TITLE,
            _fit(
                f"{place} büyük arıza nedeniyle kullanıma kapatıldı. "
                f"Kullanılabilecek soyunma odaları: {rooms}. "
                f"Bugün bu alanda {len(members)} üyenin randevusu var; randevular ertelenmedi."
            ),
            entity_type="fault_report",
            entity_id=event.fault_id,
        )
    for member_user_id, reservation_id in members.items():
        notifications.notify_user(
            session,
            member_user_id,
            TITLE,
            _fit(
                f"{place} arıza nedeniyle kullanıma kapatıldı. Bugünkü randevunuz devam ediyor; "
                f"şu soyunma odalarını kullanabilirsiniz: {rooms}."
            ),
            entity_type="reservation",
            entity_id=reservation_id,
        )


def _staff_user_ids(session: Session) -> list[int]:
    return list(
        session.scalars(
            select(User.user_id)
            .join(Role, Role.role_id == User.role_id)
            .where(Role.role_name.in_(STAFF_ROLES), User.is_active)
            .order_by(User.user_id)
        )
    )


def _short(name: str) -> str:
    return name if len(name) <= NAME_MAX else name[: NAME_MAX - 1] + "…"


def _fit(message: str) -> str:
    return message if len(message) <= MESSAGE_MAX else message[: MESSAGE_MAX - 1] + "…"
