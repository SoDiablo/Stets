"""[P3-L1] #125 — credit changes of one member at the same moment (real MySQL, separate
connections, real commits).

Each test is deterministic: transaction A changes the credit and keeps its transaction open;
transaction B first takes its REPEATABLE READ snapshot (a plain read), then calls the credit
function and must wait for A. A commits, B continues and must see A's movement. Without the
member lock, or with plain (snapshot) balance reads, B would use or refund the same hour again.

The rows are committed, so the fixture removes them afterwards (the other tests run inside one
rolled-back transaction).
"""

import threading
from collections.abc import Callable, Iterator
from types import SimpleNamespace

import pytest
from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.modules.subscriptions import service
from app.modules.subscriptions.models import (
    CreditMovement,
    CreditMovementType,
    CreditPool,
    SubscriptionType,
)
from tests.factories import (
    make_credit_movement,
    make_facility,
    make_member,
    make_reservation,
    make_subscription,
)

# B must still be waiting after this long; without a lock it finishes in milliseconds.
STILL_WAITING_AFTER = 1.5
JOIN_TIMEOUT = 30


@pytest.fixture
def committed_package(migrated_engine: Engine) -> Iterator[SimpleNamespace]:
    """A member with a 1-hour package and two reservations, committed."""
    make_session = sessionmaker(bind=migrated_engine, expire_on_commit=False)
    with make_session() as session:
        member = make_member(session)
        facility = make_facility(session)
        package = make_subscription(
            session,
            member,
            subscription_type=SubscriptionType.PAKET,
            package_hours=1,
        )
        make_credit_movement(
            session,
            member,
            pool=CreditPool.PAKET,
            subscription_id=package.subscription_id,
            movement_type=CreditMovementType.PAKET,
            hours=1,
        )
        first, second = (
            make_reservation(session, facility=facility, member=member) for _ in range(2)
        )
        session.commit()
        rows = SimpleNamespace(
            member_user_id=member.user_id,
            person_id=member.person_id,
            # make_subscription always creates its own Teknik Personel user as created_by.
            staff_id=package.created_by,
            facility_id=facility.facility_id,
            subscription_id=package.subscription_id,
            first=first.reservation_id,
            second=second.reservation_id,
            make_session=make_session,
        )
    yield rows
    with migrated_engine.begin() as connection:
        ids = {
            "m": rows.member_user_id,
            "p": rows.person_id,
            "s": rows.staff_id,
            "f": rows.facility_id,
            "sub": rows.subscription_id,
        }
        connection.execute(text("DELETE FROM credit_movements WHERE member_user_id = :m"), ids)
        connection.execute(text("DELETE FROM reservations WHERE member_user_id = :m"), ids)
        connection.execute(text("DELETE FROM subscriptions WHERE subscription_id = :sub"), ids)
        connection.execute(text("DELETE FROM facilities WHERE facility_id = :f"), ids)
        connection.execute(text("DELETE FROM users WHERE user_id IN (:m, :s)"), ids)
        connection.execute(text("DELETE FROM persons WHERE person_id = :p"), ids)


def committed_movements(rows: SimpleNamespace) -> list[tuple]:
    with rows.make_session() as session:
        statement = (
            select(CreditMovement)
            .where(CreditMovement.member_user_id == rows.member_user_id)
            .order_by(CreditMovement.movement_id)
        )
        return [
            (m.pool, m.movement_type, m.hours, m.reservation_id) for m in session.scalars(statement)
        ]


def race(
    rows: SimpleNamespace,
    first: Callable[[Session], object],
    second: Callable[[Session], object],
) -> tuple[object, object]:
    """Run `first` in A (kept open), then `second` in B; check B waits; commit A; return both."""
    results: dict[str, object] = {}
    failures: list[BaseException] = []
    b_has_snapshot = threading.Event()
    b_done = threading.Event()

    def run_b() -> None:
        try:
            with rows.make_session() as session:
                # The REPEATABLE READ snapshot starts here, before A commits.
                session.scalar(select(func.count()).select_from(CreditMovement))
                b_has_snapshot.set()
                results["b"] = second(session)
                session.commit()
        except BaseException as error:  # noqa: BLE001 - reported to the test thread below
            failures.append(error)
        finally:
            b_has_snapshot.set()
            b_done.set()

    with rows.make_session() as session_a:
        results["a"] = first(session_a)  # holds the member lock, not committed yet
        thread = threading.Thread(target=run_b)
        thread.start()
        assert b_has_snapshot.wait(JOIN_TIMEOUT)
        waited = not b_done.wait(STILL_WAITING_AFTER)
        session_a.commit()
    thread.join(JOIN_TIMEOUT)

    assert failures == []
    assert waited, "B did not wait for A's credit change"
    return results["a"], results["b"]


def test_two_reservations_at_once_cannot_spend_the_same_hour(committed_package):
    rows = committed_package

    a, b = race(
        rows,
        lambda s: service.consume_credit(s, rows.member_user_id, rows.first),
        lambda s: service.consume_credit(s, rows.member_user_id, rows.second),
    )

    assert (a, b) == (True, False)
    used = [m for m in committed_movements(rows) if m[1] == CreditMovementType.KULLANIM]
    assert used == [(CreditPool.PAKET, CreditMovementType.KULLANIM, -1, rows.first)]


def test_the_same_reservation_paid_twice_at_once_uses_one_hour(committed_package):
    rows = committed_package

    a, b = race(
        rows,
        lambda s: service.consume_credit(s, rows.member_user_id, rows.first),
        lambda s: service.consume_credit(s, rows.member_user_id, rows.first),
    )

    assert (a, b) == (True, True)
    used = [m for m in committed_movements(rows) if m[1] == CreditMovementType.KULLANIM]
    assert len(used) == 1


def test_two_refunds_at_once_give_the_hour_back_only_once(committed_package):
    rows = committed_package
    with rows.make_session() as session:
        assert service.consume_credit(session, rows.member_user_id, rows.first) is True
        session.commit()

    def refund(session: Session) -> None:
        service.grant_credit(
            session, rows.member_user_id, CreditMovementType.IADE, reservation_id=rows.first
        )

    race(rows, refund, refund)

    refunds = [m for m in committed_movements(rows) if m[1] == CreditMovementType.IADE]
    assert refunds == [(CreditPool.PAKET, CreditMovementType.IADE, 1, rows.first)]


def test_both_read_before_either_writes_still_spends_one_hour(committed_package, monkeypatch):
    """The member lock's own job: A has read the balance (1) and is about to write; B starts
    now. B must wait before it reads; otherwise both would see 1 hour and both spend it (or one
    would be aborted by a deadlock)."""
    rows = committed_package
    original_add = service._add
    a_about_to_write = threading.Event()
    b_calling = threading.Event()
    thread_a: list[threading.Thread] = []

    def pausing_add(*args, **kwargs):
        if thread_a and threading.current_thread() is thread_a[0]:
            a_about_to_write.set()
            assert b_calling.wait(JOIN_TIMEOUT)
            # B has called consume_credit; give it time to read if it is not blocked.
            threading.Event().wait(STILL_WAITING_AFTER)
        return original_add(*args, **kwargs)

    monkeypatch.setattr(service, "_add", pausing_add)
    results: dict[str, object] = {}
    failures: list[BaseException] = []

    def run(name: str, reservation_id: int, before_call: Callable[[], None]) -> None:
        try:
            with rows.make_session() as session:
                session.scalar(select(func.count()).select_from(CreditMovement))
                before_call()
                results[name] = service.consume_credit(session, rows.member_user_id, reservation_id)
                session.commit()
        except BaseException as error:  # noqa: BLE001 - reported to the test thread below
            failures.append(error)

    thread_a.append(threading.Thread(target=run, args=("a", rows.first, lambda: None)))
    thread_a[0].start()
    assert a_about_to_write.wait(JOIN_TIMEOUT)
    thread_b = threading.Thread(target=run, args=("b", rows.second, b_calling.set))
    thread_b.start()
    for thread in (thread_a[0], thread_b):
        thread.join(JOIN_TIMEOUT)

    assert failures == []
    assert (results["a"], results["b"]) == (True, False)
    used = [m for m in committed_movements(rows) if m[1] == CreditMovementType.KULLANIM]
    assert used == [(CreditPool.PAKET, CreditMovementType.KULLANIM, -1, rows.first)]


def test_a_make_up_hour_granted_meanwhile_is_seen_by_the_waiting_reservation(committed_package):
    """A grants a make-up hour while B books: B waits, then sees and uses that hour first."""
    rows = committed_package

    race(
        rows,
        lambda s: service.grant_credit(s, rows.member_user_id, CreditMovementType.TELAFI),
        lambda s: service.consume_credit(s, rows.member_user_id, rows.first),
    )

    used = [m for m in committed_movements(rows) if m[1] == CreditMovementType.KULLANIM]
    assert used == [(CreditPool.TELAFI, CreditMovementType.KULLANIM, -1, rows.first)]
