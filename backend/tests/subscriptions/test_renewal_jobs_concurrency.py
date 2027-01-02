"""[P3-L3] #127 — the jobs run twice at the same moment, and a failing run is rolled back.

Real MySQL, separate connections, real commits; the fixture removes its rows afterwards.
Each race is deterministic: run A does its work and keeps its transaction open; run B first
takes its REPEATABLE READ snapshot, then runs the job and must wait for A's row locks; A
commits; B must then find nothing left to do.
"""

import threading
import time
from collections.abc import Callable, Iterator
from datetime import timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.audit import AuditAction
from app.core.models import AuditLog, User
from app.core.scheduler import create_scheduler, session_job
from app.core.time import today_local
from app.modules.notifications import service as notifications
from app.modules.notifications.models import Notification
from app.modules.subscriptions import jobs
from app.modules.subscriptions.models import Subscription, SubscriptionStatus
from tests.factories import make_member, make_subscription

STILL_WAITING_AFTER = 1.5
JOIN_TIMEOUT = 30


@pytest.fixture
def committed(migrated_engine: Engine) -> Iterator[SimpleNamespace]:
    """Two members: one subscription ending in 5 days, one 6 days past its end (5 grace days)."""
    make_session = sessionmaker(bind=migrated_engine, expire_on_commit=False)
    today = today_local()
    with make_session() as session:
        members = [make_member(session) for _ in range(2)]
        expiring = make_subscription(
            session, members[0], starts_on=today - timedelta(days=25), ends_on=today + timedelta(5)
        )
        lapsed = make_subscription(
            session, members[1], starts_on=today - timedelta(days=36), ends_on=today - timedelta(6)
        )
        session.commit()
        rows = SimpleNamespace(
            make_session=make_session,
            expiring=expiring.subscription_id,
            lapsed=lapsed.subscription_id,
            users=[m.user_id for m in members] + [expiring.created_by, lapsed.created_by],
            persons=[m.person_id for m in members],
        )
    yield rows
    with migrated_engine.begin() as connection:
        subscriptions = {"a": rows.expiring, "b": rows.lapsed}
        connection.execute(
            text(
                "DELETE FROM notifications WHERE entity_type = 'subscription'"
                " AND entity_id IN (:a, :b)"
            ),
            subscriptions,
        )
        connection.execute(
            text(
                "DELETE FROM audit_logs WHERE entity_type = 'subscription'"
                " AND entity_id IN (:a, :b)"
            ),
            subscriptions,
        )
        connection.execute(
            text("DELETE FROM subscriptions WHERE subscription_id IN (:a, :b)"), subscriptions
        )
        for user_id in rows.users:
            connection.execute(text("DELETE FROM users WHERE user_id = :u"), {"u": user_id})
        for person_id in rows.persons:
            connection.execute(text("DELETE FROM persons WHERE person_id = :p"), {"p": person_id})


def race(rows: SimpleNamespace, job: Callable[[Session], int]) -> tuple[int, int]:
    results: dict[str, int] = {}
    failures: list[BaseException] = []
    b_has_snapshot = threading.Event()
    b_done = threading.Event()

    def run_b() -> None:
        try:
            with rows.make_session() as session:
                session.scalar(select(func.count()).select_from(Subscription))  # snapshot now
                b_has_snapshot.set()
                results["b"] = job(session)
                session.commit()
        except BaseException as error:  # noqa: BLE001 - reported to the test thread below
            failures.append(error)
        finally:
            b_has_snapshot.set()
            b_done.set()

    with rows.make_session() as session_a:
        results["a"] = job(session_a)  # holds the row locks, not committed yet
        thread = threading.Thread(target=run_b)
        thread.start()
        assert b_has_snapshot.wait(JOIN_TIMEOUT)
        waited = not b_done.wait(STILL_WAITING_AFTER)
        session_a.commit()
    thread.join(JOIN_TIMEOUT)

    assert failures == []
    assert waited, "the second run did not wait for the first one's row locks"
    return results["a"], results["b"]


def count_rows(rows: SimpleNamespace, model, **where) -> int:
    with rows.make_session() as session:
        statement = select(func.count()).select_from(model)
        for column, value in where.items():
            statement = statement.where(getattr(model, column) == value)
        return session.scalar(statement) or 0


def test_two_notice_runs_at_once_send_one_notice(committed):
    assert race(committed, jobs.notify_expiring) == (1, 0)

    assert count_rows(committed, Notification, entity_id=committed.expiring) == 1


def test_two_closing_runs_at_once_close_and_audit_once(committed):
    assert race(committed, jobs.close_expired) == (1, 0)

    with committed.make_session() as session:
        lapsed = session.get(Subscription, committed.lapsed)
        assert lapsed.status == SubscriptionStatus.KAPANDI
        audits = session.scalar(
            text(
                "SELECT COUNT(*) FROM audit_logs WHERE entity_type = 'subscription'"
                " AND entity_id = :id AND action = :action"
            ),
            {"id": committed.lapsed, "action": AuditAction.SUBSCRIPTION_CLOSED.value},
        )
    assert audits == 1


def test_the_notice_takes_the_member_lock_first_and_never_deadlocks_the_credit_order(committed):
    """Lock order users -> subscriptions (LOCKING CONTRACT). T1 behaves like the #125 credit
    functions: member row FOR UPDATE, then the subscription FOR SHARE. The notice run must wait
    at the member row without holding the subscription; T1 then reads the subscription at once.
    With the opposite order (subscription first) this is a deadlock (MySQL 1213)."""
    member_user_id = committed.users[0]
    results: list[int] = []
    failures: list[BaseException] = []
    finished = threading.Event()

    def run_notice() -> None:
        try:
            with committed.make_session() as session:
                results.append(jobs.notify_expiring(session))
                session.commit()
        except BaseException as error:  # noqa: BLE001 - reported to the test thread below
            failures.append(error)
        finally:
            finished.set()

    with committed.make_session() as t1:
        t1.execute(select(User.user_id).where(User.user_id == member_user_id).with_for_update())
        thread = threading.Thread(target=run_notice)
        thread.start()
        assert not finished.wait(STILL_WAITING_AFTER), "the notice did not wait for the member"
        t1.execute(
            select(Subscription.subscription_id)
            .where(Subscription.subscription_id == committed.expiring)
            .with_for_update(read=True)
        )
        t1.commit()
    thread.join(JOIN_TIMEOUT)

    assert failures == []
    assert results == [1]
    assert count_rows(committed, Notification, entity_id=committed.expiring) == 1


def test_a_failing_audit_write_leaves_every_subscription_open(committed, monkeypatch):
    """No closing persists without its audit entry: session_job rolls the whole run back."""

    def broken_audit(*_args, **_kwargs):
        raise RuntimeError("audit write failed")

    monkeypatch.setattr(jobs.audit, "log", broken_audit)

    with pytest.raises(RuntimeError):
        session_job(jobs.close_expired, committed.make_session)()

    with committed.make_session() as session:
        lapsed = session.get(Subscription, committed.lapsed)
        assert (lapsed.status, lapsed.closed_at) == (SubscriptionStatus.AKTIF, None)


def run_startup(rows: SimpleNamespace) -> None:
    """Start a real scheduler with only this module's jobs, on the test database, and wait until
    its one-off start-up runs are done (a start after the server was down)."""
    target = create_scheduler()
    jobs.register_jobs(target, session_factory=rows.make_session)
    target.start()
    try:
        deadline = time.monotonic() + JOIN_TIMEOUT
        while any(job.id.endswith(".startup") for job in target.get_jobs()):
            assert time.monotonic() < deadline, "the start-up runs did not finish"
            time.sleep(0.1)
    finally:
        target.shutdown(wait=True)  # waits for a run still in progress


def test_the_start_up_run_catches_up_and_a_second_start_changes_nothing(committed):
    """The server was down at 00:05 / 00:10: the next start closes the lapsed subscription and
    sends the due notice; starting again adds no second notice, closing or audit entry."""
    run_startup(committed)
    run_startup(committed)

    with committed.make_session() as session:
        lapsed = session.get(Subscription, committed.lapsed)
        expiring = session.get(Subscription, committed.expiring)
        assert lapsed.status == SubscriptionStatus.KAPANDI
        assert expiring.status == SubscriptionStatus.AKTIF
        assert expiring.renewal_notified_at is not None
    assert count_rows(committed, Notification, entity_id=committed.expiring) == 1
    assert count_rows(committed, Notification, entity_id=committed.lapsed) == 1
    closed_audits = count_rows(
        committed, AuditLog, action=AuditAction.SUBSCRIPTION_CLOSED, entity_id=committed.lapsed
    )
    assert closed_audits == 1


def test_the_daily_runs_are_after_istanbul_midnight():
    target = create_scheduler()
    jobs.register_jobs(target)

    for job_id, minute in (
        ("subscriptions.close_expired", "5"),
        ("subscriptions.notify_expiring", "10"),
    ):
        trigger = target.get_job(job_id).trigger
        fields = {field.name: str(field) for field in trigger.fields}
        assert (fields["hour"], fields["minute"], str(trigger.timezone)) == (
            "0",
            minute,
            "Europe/Istanbul",
        )


def test_a_failing_notice_run_is_rolled_back_completely(committed, monkeypatch):
    """session_job (the scheduler's wrapper) rolls back: no notice and no renewal_notified_at,
    not even for the subscriptions handled before the failure."""
    with committed.make_session() as session:
        # A second expiring subscription, so the failure happens after one notice was added.
        second = make_subscription(
            session,
            session.get(User, session.get(Subscription, committed.lapsed).member_user_id),
            starts_on=today_local() - timedelta(days=20),
            ends_on=today_local() + timedelta(days=5),
        )
        session.commit()
        committed.users.append(second.created_by)
    real_notify = notifications.notify_user
    calls = []

    def failing_second(*args, **kwargs):
        calls.append(args)
        if len(calls) == 2:
            raise RuntimeError("notification service failed")
        return real_notify(*args, **kwargs)

    monkeypatch.setattr(notifications, "notify_user", failing_second)
    try:
        with pytest.raises(RuntimeError):
            session_job(jobs.notify_expiring, committed.make_session)()

        assert len(calls) == 2
        for subscription_id in (committed.expiring, second.subscription_id):
            assert count_rows(committed, Notification, entity_id=subscription_id) == 0
            with committed.make_session() as session:
                assert session.get(Subscription, subscription_id).renewal_notified_at is None
    finally:
        with committed.make_session() as session:
            session.execute(
                text("DELETE FROM subscriptions WHERE subscription_id = :id"),
                {"id": second.subscription_id},
            )
            session.commit()
