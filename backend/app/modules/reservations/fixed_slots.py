"""Fixed-hour subscriptions - the reservations of the period (P3-L1, #125). Owner: Lina.

This file lives in the reservations module because the flow starts here: it may call the
subscriptions and facilities services, while subscriptions may not import reservations
(test_import_graph.py; architecture note on #121 and #125).

KAPSAM decision 9: a SABIT_SAAT subscription books every week of its period at once, and that
hour is kept for the subscriber. `preview` lists the dates and what would stop each one;
`create_fixed_subscription` saves the subscription and all its reservations in one transaction
(all or nothing) and commits once.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, ValidationFailedError
from app.core.models import User
from app.core.time import UtcDateTime, format_date, local_timezone, to_iso_utc, utc_now
from app.modules.facilities.facilities import service as facilities
from app.modules.reservations import service as reservations
from app.modules.reservations.slots import is_working_slot
from app.modules.subscriptions import service as subscriptions

# One reservation is one hour (P3-H1); the fixed-hour slot is a one-hour slot (P3-F0 model).
SLOT_LENGTH = timedelta(hours=1)
SOURCE = "fixed_slots"

PAST = "Geçmiş saat"
OUTSIDE_HOURS = "Çalışma saatleri dışında"
TAKEN = "Saat dolu"
CLOSED = "Alan kapalı"
NO_DATES = "Seçilen dönemde ileride kalan bu güne denk gelen tarih yok."
DATES_TAKEN = "Şu tarihlerde saat dolu: {dates}. Abonelik açılmadı."


def weekly_dates(starts_on: date, ends_on: date, weekday: int) -> list[date]:
    """Every date from `starts_on` to `ends_on` (both included) that falls on `weekday`
    (0 = Monday, as `date.weekday()` and `subscriptions.fixed_weekday`)."""
    if not 0 <= weekday <= 6:
        raise ValueError("weekday must be between 0 (Monday) and 6 (Sunday)")
    if ends_on < starts_on:
        raise ValueError("ends_on must not be before starts_on")
    first = starts_on + timedelta(days=(weekday - starts_on.weekday()) % 7)
    return [first + timedelta(weeks=n) for n in range((ends_on - first).days // 7 + 1)]


def slot_utc(day: date, start: time) -> tuple[datetime, datetime]:
    """The one-hour slot that starts at local `start` on `day`, as naive UTC datetimes (the way
    reservations store `starts_at` / `ends_at`)."""
    local_start = datetime.combine(day, start, tzinfo=local_timezone())
    starts_at = local_start.astimezone(UTC).replace(tzinfo=None)
    return starts_at, starts_at + SLOT_LENGTH


def period_slots(
    data: subscriptions.FixedSubscriptionCreate,
) -> list[tuple[date, reservations.Slot]]:
    """Every weekly (local date, UTC slot) of the period."""
    return [
        (day, slot_utc(day, data.fixed_start_time))
        for day in weekly_dates(data.starts_on, data.ends_on, data.fixed_weekday)
    ]


# --- Preview (read only) -------------------------------------------------------------------------


@dataclass(frozen=True)
class SlotCheck:
    day: date
    starts_at: datetime  # naive UTC
    ends_at: datetime
    problem: str | None  # None: the hour can be booked


class SlotCheckOut(BaseModel):
    """One week of the preview (POST /reservations/fixed-subscriptions/preview)."""

    day: date  # local date
    starts_at: UtcDateTime
    ends_at: UtcDateTime
    problem: str | None  # Turkish reason, or None when the hour can be booked

    @classmethod
    def from_check(cls, check: SlotCheck) -> "SlotCheckOut":
        return cls(
            day=check.day, starts_at=check.starts_at, ends_at=check.ends_at, problem=check.problem
        )


class FixedSubscriptionCreated(BaseModel):
    subscription_id: int
    reservation_count: int


def preview(session: Session, data: subscriptions.FixedSubscriptionCreate) -> list[SlotCheck]:
    """Every date of the period and what would stop it: a past hour, outside the area's working
    hours, taken by another reservation, or a closure. Read only; creation checks again."""
    area = facilities.get_facility(session, data.facility_id)
    pairs = period_slots(data)
    taken = set(reservations.find_conflicts(session, data.facility_id, [s for _, s in pairs]))
    now = utc_now()
    checks = []
    for day, slot in pairs:
        if slot[0] <= now:
            problem = PAST
        elif not is_working_slot(slot, area.opens_at, area.closes_at):
            problem = OUTSIDE_HOURS
        elif slot in taken:
            problem = TAKEN
        elif facilities.is_closed(session, data.facility_id, *slot):
            problem = CLOSED
        else:
            problem = None
        checks.append(SlotCheck(day, slot[0], slot[1], problem))
    return checks


# --- Creation (one transaction) ------------------------------------------------------------------


def create_fixed_subscription(
    session: Session, actor: User, data: subscriptions.FixedSubscriptionCreate
) -> tuple[int, list[int]]:
    """Open the subscription and book every remaining week of the period, all or nothing; one
    commit. Returns (subscription_id, reservation ids).

    - Only the dates still ahead are booked (a period may start today or earlier).
    - Taken dates are listed first (ConflictError, details.taken_slots) and nothing is created.
    - Every other refusal of the booking rules (working hours, closure, area not open, no phone,
      overdue zimmet BR-09) comes from `create_reservations_bulk` with its own message; the
      transaction is rolled back, so no subscription is left without its reservations.
    - Lock order as in a booking: the area row first, then the member (the subscription insert
      and the bulk booking take the member lock after it).
    """
    try:
        facilities.get_facility(session, data.facility_id, for_update=True)
        now = utc_now()
        pairs = [(day, slot) for day, slot in period_slots(data) if slot[0] > now]
        if not pairs:
            raise ValidationFailedError({"ends_on": NO_DATES}, NO_DATES)
        slots = [slot for _, slot in pairs]
        if taken := reservations.find_conflicts(session, data.facility_id, slots):
            days = [day for day, slot in pairs if slot in taken]
            raise ConflictError(
                DATES_TAKEN.format(dates=", ".join(format_date(day) for day in days)),
                details={
                    "taken_slots": [
                        {"starts_at": to_iso_utc(s[0]), "ends_at": to_iso_utc(s[1])} for s in taken
                    ]
                },
            )
        subscription = subscriptions.add_fixed_subscription(session, actor, data)
        ids = reservations.create_reservations_bulk(
            session,
            member_user_id=data.member_user_id,
            facility_id=data.facility_id,
            slots=slots,
            created_by=actor.user_id,
            subscription_id=subscription.subscription_id,
            source=SOURCE,
        )
        session.commit()
    except Exception:
        session.rollback()
        raise
    return subscription.subscription_id, ids
