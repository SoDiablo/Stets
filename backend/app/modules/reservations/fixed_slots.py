"""Fixed-hour subscriptions — the reservations of the period (P3-L1, #125). Owner: Lina.

This file lives in the reservations module because the flow starts here: it may call the
subscriptions and facilities services, while subscriptions may not import reservations
(test_import_graph.py; architecture note on #121 and #125).

So far only the date arithmetic is here. Creating the subscription and all its reservations in
one transaction waits for the reservation-creation interface agreed with P3-H1 (#121).
"""

from datetime import UTC, date, datetime, time, timedelta

from app.core.time import local_timezone

# One reservation is one hour (P3-H1); the fixed-hour slot is a one-hour slot (P3-F0 model).
SLOT_LENGTH = timedelta(hours=1)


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
