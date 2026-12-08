"""Time helpers.

- Storage: timestamps are naive UTC `DATETIME`; calendar values (due_date, next_date …) are `DATE`.
- "Today" for business rules (overdue, maintenance due) is the calendar date in Europe/Istanbul.
- Display: `GG.AA.YYYY` and `GG.AA.YYYY SS:dd` in Europe/Istanbul.
- API: timestamps are serialized as ISO 8601 UTC with `Z` (use `UtcDateTime` in schemas).

Always call `utc_now()` / `today_local()` instead of `datetime.now()` / `date.today()`, so tests
can freeze the clock with `frozen_time(...)`.
"""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from functools import lru_cache
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import PlainSerializer

from app.core.config import get_settings


def _system_clock() -> datetime:
    return datetime.now(UTC)


_clock: Callable[[], datetime] = _system_clock


@lru_cache
def local_timezone() -> ZoneInfo:
    return ZoneInfo(get_settings().app_timezone)


def utc_now() -> datetime:
    """Current time as naive UTC (the form stored in DATETIME columns)."""
    return _clock().astimezone(UTC).replace(tzinfo=None)


def local_now() -> datetime:
    """Current time as an aware datetime in the application time zone."""
    return _clock().astimezone(local_timezone())


def today_local() -> date:
    """Today's calendar date in the application time zone (Europe/Istanbul)."""
    return local_now().date()


def to_local(value: datetime) -> datetime:
    """Convert a stored naive-UTC (or aware) datetime to the application time zone."""
    aware = value.replace(tzinfo=UTC) if value.tzinfo is None else value
    return aware.astimezone(local_timezone())


def format_date(value: date) -> str:
    """`03.11.2026`"""
    return value.strftime("%d.%m.%Y")


def format_datetime(value: datetime) -> str:
    """`03.11.2026 12:15` in the application time zone (input: stored naive UTC or aware)."""
    return to_local(value).strftime("%d.%m.%Y %H:%M")


def to_iso_utc(value: datetime) -> str:
    """`2026-11-03T09:15:00Z` (input: stored naive UTC or aware)."""
    aware = value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
    return aware.replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


# Use in response schemas for timestamp fields: `created_at: UtcDateTime`.
UtcDateTime = Annotated[datetime, PlainSerializer(to_iso_utc, return_type=str)]


@contextmanager
def frozen_time(at: datetime) -> Iterator[None]:
    """Test helper: make utc_now()/local_now()/today_local() return `at` (aware or naive UTC)."""
    global _clock
    fixed = at.replace(tzinfo=UTC) if at.tzinfo is None else at
    previous = _clock
    _clock = lambda: fixed  # noqa: E731
    try:
        yield
    finally:
        _clock = previous
