"""Time helpers: UTC storage, Istanbul calendar and display, API serialization (M1-KUS-03)."""

from datetime import UTC, date, datetime, timedelta, timezone

from pydantic import BaseModel

from app.core.time import (
    UtcDateTime,
    format_date,
    format_datetime,
    frozen_time,
    local_now,
    to_iso_utc,
    to_local,
    today_local,
    utc_now,
)


def test_utc_now_is_naive_utc():
    with frozen_time(datetime(2026, 11, 3, 9, 15, 30, tzinfo=UTC)):
        assert utc_now() == datetime(2026, 11, 3, 9, 15, 30)
        assert utc_now().tzinfo is None


def test_today_follows_istanbul_midnight():
    # Europe/Istanbul is UTC+3: 20:59 UTC is still 8 December, 21:00 UTC is already 9 December.
    with frozen_time(datetime(2026, 12, 8, 20, 59, tzinfo=UTC)):
        before_midnight = today_local()
    with frozen_time(datetime(2026, 12, 8, 21, 0, tzinfo=UTC)):
        after_midnight = today_local()

    assert (before_midnight, after_midnight) == (date(2026, 12, 8), date(2026, 12, 9))


def test_local_now_is_aware_istanbul_time():
    with frozen_time(datetime(2026, 11, 3, 9, 15, tzinfo=UTC)):
        now = local_now()

    assert (now.hour, now.utcoffset()) == (12, timedelta(hours=3))


def test_display_formats():
    stored = datetime(2026, 11, 3, 9, 15)  # naive UTC, as read from the database

    assert format_date(date(2026, 11, 3)) == "03.11.2026"
    assert format_datetime(stored) == "03.11.2026 12:15"
    assert to_local(stored).isoformat() == "2026-11-03T12:15:00+03:00"


def test_iso_utc_serialization():
    assert to_iso_utc(datetime(2026, 11, 3, 9, 15, 0, 123456)) == "2026-11-03T09:15:00Z"
    istanbul = timezone(timedelta(hours=3))
    assert to_iso_utc(datetime(2026, 11, 3, 12, 15, tzinfo=istanbul)) == "2026-11-03T09:15:00Z"


def test_utc_datetime_type_in_response_schemas():
    class Item(BaseModel):
        created_at: UtcDateTime

    item = Item(created_at=datetime(2026, 11, 3, 9, 15))

    assert item.model_dump(mode="json") == {"created_at": "2026-11-03T09:15:00Z"}


def test_frozen_time_restores_the_real_clock():
    with frozen_time(datetime(2000, 1, 1, tzinfo=UTC)):
        pass

    assert abs(utc_now() - datetime.now(UTC).replace(tzinfo=None)) < timedelta(seconds=5)
