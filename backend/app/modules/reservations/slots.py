"""One-hour slots of an area: local working hours <-> naive UTC (P3-H1). Pure functions."""

from datetime import UTC, date, datetime, time, timedelta

from app.core.time import local_timezone, to_local

Slot = tuple[datetime, datetime]  # (starts_at, ends_at), naive UTC; the end is not included

SLOT_LENGTH = timedelta(hours=1)
# A member can book from now until the end of the day this many days ahead.
BOOKING_WINDOW_DAYS = 14


def local_to_utc(day: date, at: time = time.min) -> datetime:
    """A local (Europe/Istanbul) date and time as naive UTC, the form the database stores."""
    return datetime.combine(day, at, tzinfo=local_timezone()).astimezone(UTC).replace(tzinfo=None)


def day_range(first: date, last: date) -> Slot:
    """From the start of local day `first` to the end of local day `last`."""
    return local_to_utc(first), local_to_utc(last + timedelta(days=1))


def day_slots(day: date, opens_at: time, closes_at: time) -> list[Slot]:
    """The whole-hour slots that fit between the working hours of one local day."""
    opens = datetime.combine(day, opens_at)
    start = opens.replace(minute=0, second=0, microsecond=0)
    if start < opens:
        start += SLOT_LENGTH
    closes = datetime.combine(day, closes_at)
    found = []
    while start + SLOT_LENGTH <= closes:
        starts_at = local_to_utc(day, start.time())
        found.append((starts_at, starts_at + SLOT_LENGTH))
        start += SLOT_LENGTH
    return found


def is_working_slot(slot: Slot, opens_at: time, closes_at: time) -> bool:
    return slot in day_slots(to_local(slot[0]).date(), opens_at, closes_at)
