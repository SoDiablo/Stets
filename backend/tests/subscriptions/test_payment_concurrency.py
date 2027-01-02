"""[P3-L2] #126 — two staff confirm the same payment at the same moment (real MySQL, separate
connections, real commits).

Deterministic: A marks the subscription paid and keeps its transaction open; B first takes its
REPEATABLE READ snapshot (a plain read), then calls `mark_paid` and must wait for A's row lock. A
commits; B must then see ODENDI and get 409, so `paid_at` / `paid_marked_by` stay A's and only one
audit row exists. Without the lock B would read the old snapshot and overwrite A's record.

The rows are committed, so the fixture removes them afterwards.
"""

import threading
from collections.abc import Iterator
from types import SimpleNamespace

import pytest
from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import sessionmaker

from app.core import audit
from app.core.audit import AuditAction
from app.core.errors import ConflictError
from app.core.models import AuditLog, RoleName, User
from app.modules.subscriptions import repository
from app.modules.subscriptions.models import PaymentStatus, Subscription
from app.modules.subscriptions.payments import service as payments
from app.modules.subscriptions.payments.schemas import PaymentCreate
from tests.factories import make_member, make_subscription, make_user

STILL_WAITING_AFTER = 1.5  # without the lock B finishes in milliseconds
JOIN_TIMEOUT = 30


@pytest.fixture
def committed_subscription(migrated_engine: Engine) -> Iterator[SimpleNamespace]:
    make_session = sessionmaker(bind=migrated_engine, expire_on_commit=False)
    with make_session() as session:
        member = make_member(session)
        subscription = make_subscription(session, member)
        first = make_user(session, RoleName.YONETICI)
        second = make_user(session, RoleName.TEKNIK_PERSONEL)
        session.commit()
        rows = SimpleNamespace(
            make_session=make_session,
            subscription_id=subscription.subscription_id,
            member_id=member.user_id,
            person_id=member.person_id,
            creator_id=subscription.created_by,
            first_id=first.user_id,
            second_id=second.user_id,
        )
    yield rows
    with migrated_engine.begin() as connection:
        ids = {
            "sub": rows.subscription_id,
            "m": rows.member_id,
            "c": rows.creator_id,
            "a": rows.first_id,
            "b": rows.second_id,
            "p": rows.person_id,
        }
        connection.execute(
            text("DELETE FROM audit_logs WHERE entity_type = 'subscription' AND entity_id = :sub"),
            ids,
        )
        connection.execute(
            text("DELETE FROM subscription_payments WHERE subscription_id = :sub"), ids
        )
        connection.execute(text("DELETE FROM notifications WHERE user_id = :m"), ids)
        connection.execute(text("DELETE FROM subscriptions WHERE subscription_id = :sub"), ids)
        connection.execute(text("DELETE FROM users WHERE user_id IN (:m, :c, :a, :b)"), ids)
        connection.execute(text("DELETE FROM persons WHERE person_id = :p"), ids)


def saved_payment(rows: SimpleNamespace) -> tuple:
    with rows.make_session() as session:
        saved = session.get(Subscription, rows.subscription_id)
        audits = session.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(
                AuditLog.action == AuditAction.SUBSCRIPTION_PAYMENT_MARKED,
                AuditLog.entity_id == rows.subscription_id,
            )
        )
        return saved.payment_status, saved.paid_at, saved.paid_marked_by, audits


def test_when_the_audit_fails_nothing_of_the_payment_is_saved(committed_subscription, monkeypatch):
    """Like a failed request: the error leaves the service and the session is closed."""
    rows = committed_subscription

    def broken_log(*_args, **_kwargs):
        raise RuntimeError("audit down")

    monkeypatch.setattr(audit, "log", broken_log)
    with rows.make_session() as session, pytest.raises(RuntimeError, match="audit down"):
        payments.mark_paid(session, session.get(User, rows.first_id), rows.subscription_id)

    assert saved_payment(rows) == (PaymentStatus.ODEME_BEKLENIYOR, None, None, 0)


def test_two_confirmations_at_once_record_the_payment_once(committed_subscription):
    rows = committed_subscription
    failures: list[BaseException] = []
    b_has_snapshot = threading.Event()
    b_done = threading.Event()

    def run_b() -> None:
        try:
            with rows.make_session() as session:
                session.scalar(select(func.count()).select_from(Subscription))  # snapshot now
                b_has_snapshot.set()
                second = session.get(User, rows.second_id)
                with pytest.raises(ConflictError):
                    payments.mark_paid(session, second, rows.subscription_id)
        except BaseException as error:  # noqa: BLE001 - reported to the test thread below
            failures.append(error)
        finally:
            b_has_snapshot.set()
            b_done.set()

    with rows.make_session() as session_a:
        first = session_a.get(User, rows.first_id)
        payments.add_payment(session_a, first, rows.subscription_id)  # holds the row lock
        thread = threading.Thread(target=run_b)
        thread.start()
        assert b_has_snapshot.wait(JOIN_TIMEOUT)
        waited = not b_done.wait(STILL_WAITING_AFTER)
        session_a.commit()
    thread.join(JOIN_TIMEOUT)

    assert failures == []
    assert waited, "B did not wait for A's payment"
    status, paid_at, marked_by, audits = saved_payment(rows)
    assert (status, marked_by, audits) == (PaymentStatus.ODENDI, rows.first_id, 1)
    assert paid_at is not None


def test_two_payments_at_once_cannot_exceed_the_price(committed_subscription):
    """#175: both staff see 1.000 TL open and record 600 TL; one of them must be refused."""
    rows = committed_subscription
    with rows.make_session() as session:
        session.get(Subscription, rows.subscription_id).price = 1000
        session.commit()
    start = threading.Barrier(2)
    results: list[str] = []

    def run(user_id: int) -> None:
        with rows.make_session() as session:
            user = session.get(User, user_id)  # the snapshot is taken before the other commits
            start.wait(JOIN_TIMEOUT)
            try:
                payments.record_payment(
                    session, user, rows.subscription_id, PaymentCreate(amount=600, method="KART")
                )
                results.append("saved")
            except ConflictError as error:
                results.append(error.message)

    threads = [threading.Thread(target=run, args=(key,)) for key in (rows.first_id, rows.second_id)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(JOIN_TIMEOUT)

    assert sorted(results) == sorted(["saved", payments.TOO_MUCH.format(remaining="400,00 TL")])
    with rows.make_session() as session:
        assert repository.paid_totals(session, [rows.subscription_id]) == {
            rows.subscription_id: 600
        }
