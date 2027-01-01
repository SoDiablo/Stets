"""[P3-L1] #125 — subscription periods from the dates (KAPSAM decision 7). Pure, no database."""

from datetime import date

import pytest

from app.modules.subscriptions.periods import SubscriptionPeriod, grace_ends_on, period_on

STARTS = date(2027, 1, 31)
ENDS = date(2027, 2, 28)


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2027, 1, 30), SubscriptionPeriod.BASLAMADI),
        (date(2027, 1, 31), SubscriptionPeriod.GECERLI),  # first day included
        (date(2027, 2, 28), SubscriptionPeriod.GECERLI),  # last day included
        (date(2027, 3, 1), SubscriptionPeriod.EK_SURE),  # grace day 1
        (date(2027, 3, 5), SubscriptionPeriod.EK_SURE),  # grace day 5
        (date(2027, 3, 6), SubscriptionPeriod.BITTI),
    ],
)
def test_period_on_each_boundary(day, expected):
    assert period_on(STARTS, ENDS, 5, day) == expected


def test_calendar_dates_not_30_day_months():
    # February 2027 has 28 days; the grace end is counted in calendar days from ends_on.
    assert grace_ends_on(ENDS, 5) == date(2027, 3, 5)
    assert grace_ends_on(date(2028, 2, 28), 5) == date(2028, 3, 4)  # leap year


def test_without_grace_days_the_day_after_the_end_is_over():
    assert period_on(STARTS, ENDS, 0, date(2027, 3, 1)) == SubscriptionPeriod.BITTI
