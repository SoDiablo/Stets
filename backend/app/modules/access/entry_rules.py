"""Entry and exit rules (P3-H4). Owner: Hussam. Only this package's service.py calls them.

They only decide. `service.check_in / check_out` lock the member's row first (two gates cannot
decide for one member at the same time) and write the access log and the commit is the caller's.

Courts are entered with a reservation, open-access areas (fitness, pool) with an unlimited
subscription. "Inside" = the member's last accepted log, in any area, is GIRIS.
"""

from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.time import format_datetime, today_local, utc_now
from app.modules.access import repository
from app.modules.access.models import AccessDirection, AccessLog
from app.modules.facilities.facilities import service as facilities
from app.modules.reservations import service as reservations
from app.modules.subscriptions import service as subscriptions

EARLY_ENTRY = timedelta(minutes=30)

AREA_CLOSED = "Bu alan şu an kapalı, giriş yapılamaz."
AREA_NOT_OPEN = "Bu alan şu an kullanıma açık değil, giriş yapılamaz."
NOT_INSIDE = "İçeride görünmüyorsunuz. Çıkış için önce giriş yapmış olmalısınız."
NO_RESERVATION = "Bu alanda şu an için geçerli bir randevunuz yok."
NO_SUBSCRIPTION = "Bu alan için geçerli bir sınırsız aboneliğiniz yok."


@dataclass(frozen=True)
class AccessDecision:
    accepted: bool
    reason: str | None = None  # Turkish refusal reason shown on the gate screen
    # What gave the right to enter; written to the access log.
    reservation_id: int | None = None
    subscription_id: int | None = None


def entry_decision(session: Session, member_user_id: int, facility_id: int) -> AccessDecision:
    """May the member enter this area now (30-min early entry, anti-passback, valid booking)?"""
    inside = inside_log(session, member_user_id)
    if inside is not None:
        name = facilities.get_facility(session, inside.facility_id).name
        return AccessDecision(False, f"Zaten içeride görünüyorsunuz: {name}. Önce çıkış yapın.")
    area = facilities.get_facility(session, facility_id)
    if area.status != facilities.FacilityStatus.ACIK:
        return AccessDecision(False, AREA_NOT_OPEN)
    now = utc_now()
    if facilities.is_closed(session, facility_id, now, now + timedelta(seconds=1)):
        return AccessDecision(False, AREA_CLOSED)
    if is_open_access(area):
        return _by_subscription(session, member_user_id, facility_id)
    return _by_reservation(session, member_user_id, facility_id)


def exit_decision(session: Session, member_user_id: int, facility_id: int) -> AccessDecision:
    """May the member leave this area now? Only someone who is inside, whatever its status."""
    inside = inside_log(session, member_user_id)
    if inside is None:
        return AccessDecision(False, NOT_INSIDE)
    if inside.facility_id != facility_id:
        area = facilities.get_facility(session, inside.facility_id).name
        return AccessDecision(False, f"Bu alanda değil, {area} alanında içeride görünüyorsunuz.")
    return AccessDecision(True)


def is_open_access(area) -> bool:
    """Fitness and pool: no reservations, entered with an unlimited subscription."""
    return (
        area.area_type not in reservations.BOOKABLE_AREA_TYPES
        and area.area_type not in facilities.SUPPORT_AREA_TYPES
    )


def inside_log(session: Session, member_user_id: int) -> AccessLog | None:
    """The entry that is still open. Lock the member first."""
    last = repository.last_accepted_for_update(session, member_user_id)
    return last if last is not None and last.direction == AccessDirection.GIRIS else None


def _by_reservation(session: Session, member_user_id: int, facility_id: int) -> AccessDecision:
    now = utc_now()
    upcoming = [
        item
        for item in reservations.list_for_user(session, member_user_id)  # earliest first
        if item.facility_id == facility_id
        and item.status == reservations.ReservationStatus.AKTIF
        and item.ends_at > now
    ]
    if not upcoming:
        return AccessDecision(False, NO_RESERVATION)
    opens_at = upcoming[0].starts_at - EARLY_ENTRY
    if now < opens_at:
        return AccessDecision(
            False, f"Randevunuz için giriş {format_datetime(opens_at)} itibarıyla açılır."
        )
    return AccessDecision(True, reservation_id=upcoming[0].reservation_id)


def _by_subscription(session: Session, member_user_id: int, facility_id: int) -> AccessDecision:
    today = today_local()
    area_type = facilities.get_facility(session, facility_id).area_type
    for item in subscriptions.get_active_for_user(session, member_user_id):
        if (
            item.subscription_type == subscriptions.SubscriptionType.SINIRSIZ
            # The list also has subscriptions that start later; the grace period still counts.
            and item.starts_on <= today <= item.ends_on + timedelta(days=item.grace_days)
            and (
                item.facility_id is None
                or facilities.get_facility(session, item.facility_id).area_type == area_type
            )
        ):
            return AccessDecision(True, subscription_id=item.subscription_id)
    return AccessDecision(False, NO_SUBSCRIPTION)
