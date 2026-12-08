"""Scheduler hook (Sistem / Zamanlayıcı; M1-KUS-03)."""

import threading
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from apscheduler.schedulers.base import BaseScheduler
from apscheduler.triggers.cron import CronTrigger
from fastapi.testclient import TestClient

from app import main
from app.core import scheduler
from app.core.config import Settings
from app.core.time import frozen_time


@pytest.fixture(autouse=True)
def no_registrations() -> Iterator[None]:
    scheduler.clear_registrations()
    yield
    scheduler.clear_registrations()


class FakeSession:
    """Records commit/rollback; stands in for the database session given to a job."""

    def __init__(self) -> None:
        self.events: list[str] = []

    def __enter__(self) -> "FakeSession":
        return self

    def __exit__(self, *_: object) -> None:
        self.events.append("close")

    def commit(self) -> None:
        self.events.append("commit")

    def rollback(self) -> None:
        self.events.append("rollback")


def job_ids(target: BaseScheduler) -> set[str]:
    return {job.id for job in target.get_jobs()}


def test_register_is_idempotent():
    def register_jobs(_: BaseScheduler) -> None: ...

    scheduler.register(register_jobs)
    scheduler.register(register_jobs)

    assert scheduler.registered() == (register_jobs,)


def test_start_runs_registered_jobs_once_at_startup_and_keeps_the_daily_job():
    session = FakeSession()
    ran = threading.Event()
    calls: list[object] = []

    def nightly(job_session: object) -> None:
        calls.append(job_session)
        ran.set()

    def register_jobs(target: BaseScheduler) -> None:
        scheduler.add_daily_job(
            target,
            nightly,
            job_id="test.nightly",
            hour=0,
            minute=5,
            session_factory=lambda: session,
        )

    scheduler.register(register_jobs)
    scheduler.register(lambda target: register_jobs(target))  # same job id registered twice
    running = scheduler.start_scheduler()
    try:
        assert ran.wait(timeout=10), "startup run did not happen"
        assert running.running
        assert str(running.timezone) == "Europe/Istanbul"
        # The one-off startup job is gone after running; one daily job remains (no duplicate).
        assert job_ids(running) == {"test.nightly"}
    finally:
        running.shutdown(wait=True)

    assert calls == [session]
    assert session.events == ["commit", "close"]


def test_daily_job_runs_at_fixed_istanbul_time_and_at_startup():
    target = scheduler.create_scheduler()

    def mark_overdue(_session: object) -> None: ...

    with frozen_time(datetime(2026, 12, 8, 10, 0, tzinfo=UTC)):
        scheduler.add_daily_job(
            target, mark_overdue, job_id="assignments.mark_overdue", hour=0, minute=5
        )

    daily = target.get_job("assignments.mark_overdue")
    startup = target.get_job("assignments.mark_overdue.startup")
    assert job_ids(target) == {"assignments.mark_overdue", "assignments.mark_overdue.startup"}
    assert isinstance(daily.trigger, CronTrigger)
    fields = {field.name: str(field) for field in daily.trigger.fields}
    assert (fields["hour"], fields["minute"]) == ("0", "5")
    assert str(daily.trigger.timezone) == "Europe/Istanbul"
    assert startup.trigger.run_date.isoformat() == "2026-12-08T13:00:00+03:00"


def test_daily_job_can_skip_the_startup_run():
    target = scheduler.create_scheduler()

    scheduler.add_daily_job(
        target, lambda _s: None, job_id="x.daily", hour=0, minute=10, run_at_startup=False
    )

    assert job_ids(target) == {"x.daily"}


def test_session_job_commits_on_success():
    session = FakeSession()
    seen: list[object] = []

    scheduler.session_job(seen.append, session_factory=lambda: session)()

    assert seen == [session]
    assert session.events == ["commit", "close"]


def test_session_job_rolls_back_and_reraises_on_failure():
    session = FakeSession()

    def failing(_session: object) -> None:
        raise RuntimeError("job failed")

    with pytest.raises(RuntimeError, match="job failed"):
        scheduler.session_job(failing, session_factory=lambda: session)()

    assert session.events == ["rollback", "close"]


def make_settings(app_env: str) -> Settings:
    return Settings(_env_file=None, db_password="x", jwt_secret="y", app_env=app_env)


def test_app_starts_and_stops_the_scheduler(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main, "get_settings", lambda: make_settings("development"))

    with TestClient(main.app):
        running = main.app.state.scheduler
        assert running is not None and running.running

    assert not running.running


def test_app_does_not_start_the_scheduler_in_tests(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(main, "get_settings", lambda: make_settings("test"))

    with TestClient(main.app):
        assert main.app.state.scheduler is None
