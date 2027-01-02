"""[P3-L3] #127 — two renewal requests for the same subscription at the same moment (real MySQL,
separate connections, real commits).

Deterministic: A opens the renewal and keeps its transaction open; B first takes its REPEATABLE
READ snapshot, then asks again and must wait for the member lock. A commits; B must then see the
request and get 409, so exactly one new period and one request audit exist. The fixture removes
the committed rows afterwards.
"""

import threading
from collections.abc import Iterator
from datetime import time, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import Engine, bindparam, func, select, text
from sqlalchemy.orm import sessionmaker

from app.core.audit import AuditAction
from app.core.errors import ConflictError
from app.core.models import AuditLog, User
from app.core.time import today_local
from app.modules.facilities.facilities.models import AreaType
from app.modules.reservations import service as reservations
from app.modules.reservations.fixed_slots import slot_utc
from app.modules.reservations.models import Reservation
from app.modules.subscriptions.models import Subscription, SubscriptionType
from app.modules.subscriptions.renewals import service as renewals
from tests.factories import make_facility, make_member, make_subscription

STILL_WAITING_AFTER = 1.5
JOIN_TIMEOUT = 30


@pytest.fixture
def committed(migrated_engine: Engine) -> Iterator[SimpleNamespace]:
    make_session = sessionmaker(bind=migrated_engine, expire_on_commit=False)
    today = today_local()
    with make_session() as session:
        member = make_member(session)
        old = make_subscription(
            session, member, starts_on=today - timedelta(days=27), ends_on=today + timedelta(3)
        )
        session.commit()
        rows = SimpleNamespace(
            make_session=make_session,
            old=old.subscription_id,
            member=member.user_id,
            person=member.person_id,
            creator=old.created_by,
        )
    yield rows
    with migrated_engine.begin() as connection:
        ids = {"old": rows.old, "m": rows.member, "c": rows.creator, "p": rows.person}
        connection.execute(
            text(
                "DELETE FROM audit_logs WHERE entity_type = 'subscription' AND (entity_id = :old"
                " OR entity_id IN (SELECT subscription_id FROM subscriptions"
                " WHERE renews_subscription_id = :old))"
            ),
            ids,
        )
        connection.execute(
            text("DELETE FROM subscriptions WHERE renews_subscription_id = :old"), ids
        )
        connection.execute(text("DELETE FROM subscriptions WHERE subscription_id = :old"), ids)
        connection.execute(text("DELETE FROM notifications WHERE user_id = :m"), ids)
        connection.execute(text("DELETE FROM users WHERE user_id IN (:m, :c)"), ids)
        connection.execute(text("DELETE FROM persons WHERE person_id = :p"), ids)


def test_two_requests_at_once_open_one_new_period(committed):
    rows = committed
    failures: list[BaseException] = []
    b_has_snapshot = threading.Event()
    b_done = threading.Event()

    def run_b() -> None:
        try:
            with rows.make_session() as session:
                session.scalar(select(func.count()).select_from(Subscription))  # snapshot now
                b_has_snapshot.set()
                with pytest.raises(ConflictError):
                    renewals.request_renewal(session, session.get(User, rows.member), rows.old)
        except BaseException as error:  # noqa: BLE001 - reported to the test thread below
            failures.append(error)
        finally:
            b_has_snapshot.set()
            b_done.set()

    with rows.make_session() as session_a:
        renewals.add_renewal(session_a, session_a.get(User, rows.member), rows.old)  # holds locks
        thread = threading.Thread(target=run_b)
        thread.start()
        assert b_has_snapshot.wait(JOIN_TIMEOUT)
        waited = not b_done.wait(STILL_WAITING_AFTER)
        session_a.commit()
    thread.join(JOIN_TIMEOUT)

    assert failures == []
    assert waited, "the second request did not wait for the first one"
    with rows.make_session() as session:
        new_periods = session.scalar(
            select(func.count())
            .select_from(Subscription)
            .where(Subscription.renews_subscription_id == rows.old)
        )
        requests = session.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(
                AuditLog.action == AuditAction.SUBSCRIPTION_RENEWAL_REQUESTED,
                AuditLog.entity_id == rows.old,
            )
        )
    assert (new_periods, requests) == (1, 1)


def test_a_failing_audit_write_leaves_no_new_period(committed, monkeypatch):
    """Like a failed request: the error leaves the service and the session is closed."""
    rows = committed
    from app.core import audit

    real_log = audit.log

    def broken_request_audit(session, user_id, action, *args, **kwargs):
        if action == AuditAction.SUBSCRIPTION_RENEWAL_REQUESTED:
            raise RuntimeError("audit down")
        return real_log(session, user_id, action, *args, **kwargs)

    monkeypatch.setattr(audit, "log", broken_request_audit)
    with rows.make_session() as session, pytest.raises(RuntimeError, match="audit down"):
        renewals.request_renewal(session, session.get(User, rows.member), rows.old)

    with rows.make_session() as session:
        old = session.get(Subscription, rows.old)
        assert old.renewal_requested_at is None
        assert (
            session.scalar(
                select(Subscription.subscription_id).where(
                    Subscription.renews_subscription_id == rows.old
                )
            )
            is None
        )


def test_a_booking_at_the_same_moment_wins_over_a_fixed_hour_renewal(migrated_engine: Engine):
    """Another member takes one week of the next period and has not committed yet: the renewal
    waits for the area, then is refused as a whole (no deadlock, no half period)."""
    make_session = sessionmaker(bind=migrated_engine, expire_on_commit=False)
    today = today_local()
    with make_session() as session:
        area = make_facility(session, area_type=AreaType.TENIS)
        member, other = make_member(session), make_member(session)
        ends_on = today + timedelta(3)
        old = make_subscription(
            session,
            member,
            starts_on=ends_on - timedelta(27),
            ends_on=ends_on,
            subscription_type=SubscriptionType.SABIT_SAAT,
            facility_id=area.facility_id,
            fixed_weekday=ends_on.weekday(),
            fixed_start_time=time(21, 0),
        )
        session.commit()
    outcome: list[object] = []
    done = threading.Event()

    def renew() -> None:
        try:
            with make_session() as session:
                renewals.request_renewal(
                    session, session.get(User, member.user_id), old.subscription_id
                )
                outcome.append("renewed")
        except BaseException as error:  # noqa: BLE001 - checked in the test thread below
            outcome.append(error)
        finally:
            done.set()

    try:
        with make_session() as booking:
            reservations.create_reservations_bulk(
                booking,
                member_user_id=other.user_id,
                facility_id=area.facility_id,
                slots=[slot_utc(ends_on + timedelta(14), time(21))],
                created_by=other.user_id,
                source="test",
            )
            thread = threading.Thread(target=renew)
            thread.start()
            waited = not done.wait(STILL_WAITING_AFTER)
            booking.commit()
        thread.join(JOIN_TIMEOUT)

        assert waited, "the renewal did not wait for the booking"
        assert isinstance(outcome[0], ConflictError), outcome
        with make_session() as session:
            assert session.get(Subscription, old.subscription_id).renewal_requested_at is None
            areas = select(func.count()).where(Reservation.facility_id == area.facility_id)
            assert session.scalar(areas) == 1  # only the other member's booking
    finally:
        users = [member.user_id, other.user_id, old.created_by]
        with migrated_engine.begin() as connection:
            for statement in (
                "DELETE FROM audit_logs WHERE user_id IN :users",
                "DELETE FROM reservations WHERE facility_id = :area",
                "DELETE FROM subscriptions WHERE facility_id = :area",
                "DELETE FROM facilities WHERE facility_id = :area",
                "DELETE FROM notifications WHERE user_id IN :users",
                "DELETE FROM users WHERE user_id IN :users",
                "DELETE FROM persons WHERE person_id IN :persons",
            ):
                sql = text(statement)
                values: dict[str, object] = {}
                if ":users" in statement:
                    sql, values["users"] = sql.bindparams(bindparam("users", expanding=True)), users
                if ":persons" in statement:
                    sql = sql.bindparams(bindparam("persons", expanding=True))
                    values["persons"] = [member.person_id, other.person_id]
                if ":area" in statement:
                    values["area"] = area.facility_id
                connection.execute(sql, values)
