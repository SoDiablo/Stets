"""[P3-L1] #125 — date arithmetic of fixed-hour subscriptions (reservations/fixed_slots.py).

Only the pure helpers exist so far; creating the subscription with its reservations waits for the
reservation interface of P3-H1 (#121).
"""

from datetime import date, datetime, time

import pytest

from app.modules.reservations.fixed_slots import SLOT_LENGTH, slot_utc, weekly_dates

TUESDAY = 1


def test_every_tuesday_of_the_period_both_ends_included():
    # 5 January 2027 is a Tuesday.
    assert weekly_dates(date(2027, 1, 5), date(2027, 2, 2), TUESDAY) == [
        date(2027, 1, 5),
        date(2027, 1, 12),
        date(2027, 1, 19),
        date(2027, 1, 26),
        date(2027, 2, 2),
    ]


def test_the_first_date_is_the_first_matching_weekday_after_the_start():
    # Starts on Wednesday 6 January; the first Tuesday is 12 January.
    assert weekly_dates(date(2027, 1, 6), date(2027, 1, 20), TUESDAY) == [
        date(2027, 1, 12),
        date(2027, 1, 19),
    ]


def test_across_the_end_of_the_year():
    # Monday 28 December 2026 to Monday 11 January 2027.
    assert weekly_dates(date(2026, 12, 28), date(2027, 1, 11), 0) == [
        date(2026, 12, 28),
        date(2027, 1, 4),
        date(2027, 1, 11),
    ]


def test_a_period_without_that_weekday_has_no_dates():
    # Wednesday to Monday: no Tuesday in between.
    assert weekly_dates(date(2027, 1, 6), date(2027, 1, 11), TUESDAY) == []


def test_every_date_has_the_requested_weekday():
    for weekday in range(7):
        days = weekly_dates(date(2027, 1, 1), date(2027, 3, 31), weekday)
        assert days and all(day.weekday() == weekday for day in days)
        assert all((b - a).days == 7 for a, b in zip(days, days[1:], strict=False))


@pytest.mark.parametrize("weekday", [-1, 7])
def test_an_invalid_weekday_is_refused(weekday):
    with pytest.raises(ValueError, match="weekday"):
        weekly_dates(date(2027, 1, 5), date(2027, 2, 2), weekday)


def test_an_end_before_the_start_is_refused():
    with pytest.raises(ValueError, match="ends_on"):
        weekly_dates(date(2027, 2, 2), date(2027, 1, 5), TUESDAY)


def test_a_local_slot_is_stored_as_one_hour_in_utc():
    # Istanbul is UTC+3 all year: 21:00 local is 18:00 UTC.
    starts_at, ends_at = slot_utc(date(2027, 1, 5), time(21, 0))

    assert starts_at == datetime(2027, 1, 5, 18, 0)
    assert ends_at - starts_at == SLOT_LENGTH
    assert starts_at.tzinfo is None


def test_an_early_slot_moves_to_the_previous_day_in_utc():
    starts_at, _ = slot_utc(date(2027, 1, 5), time(1, 30))

    assert starts_at == datetime(2027, 1, 4, 22, 30)
