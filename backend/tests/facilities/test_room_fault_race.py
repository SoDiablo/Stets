"""[P3-Hi4] #133 - two Büyük faults for two changing rooms of one sport area at the same time.

Each reporter must see only rooms that are really open: the room the other reporter is closing
is not an alternative. These need committed rows seen by two connections, so they use their own
data and remove it afterwards (the other tests run inside one rolled-back transaction).
"""

import contextlib
import threading
from collections.abc import Iterator
from types import SimpleNamespace

import pytest
from sqlalchemy import Engine, select, text
from sqlalchemy.orm import sessionmaker

from app.core.models import RoleName, User
from app.modules.facilities.facilities import service as facilities
from app.modules.facilities.facilities.models import AreaType, Facility, FacilityStatus
from app.modules.facilities.faults import service as faults
from app.modules.facilities.faults.schemas import FaultCreate
from tests.factories import make_facility, make_user


@pytest.fixture
def committed(migrated_engine: Engine) -> Iterator[SimpleNamespace]:
    make_session = sessionmaker(bind=migrated_engine, expire_on_commit=False)
    with make_session() as session:
        user = make_user(session, RoleName.TEKNIK_PERSONEL)
        area = make_facility(session, name="Yarış Voleybol", area_type=AreaType.VOLEYBOL)
        rooms = [
            make_facility(
                session,
                name=f"Yarış Oda {letter}",
                area_type=AreaType.SOYUNMA_ODASI,
                parent_facility_id=area.facility_id,
            )
            for letter in "ABC"
        ]
        session.commit()
        rows = SimpleNamespace(
            make_session=make_session,
            user_id=user.user_id,
            area_id=area.facility_id,
            room_ids=[room.facility_id for room in rooms],
        )
    yield rows
    ids = {"user_id": rows.user_id, "area_id": rows.area_id}
    with migrated_engine.begin() as connection:
        for statement in (
            # What the #133 follow-up may add after a Büyük fault (notifications to staff, a
            # closure of the sport area); nothing here when it is not merged.
            "DELETE FROM notifications WHERE user_id = :user_id OR (entity_type = 'fault_report'"
            " AND entity_id IN (SELECT fault_id FROM fault_reports WHERE reported_by = :user_id))",
            "DELETE FROM facility_closures WHERE facility_id = :area_id",
            "DELETE FROM audit_logs WHERE user_id = :user_id",
            "DELETE FROM facility_status_history WHERE changed_by = :user_id",
            "DELETE FROM fault_reports WHERE reported_by = :user_id",
            "DELETE FROM facilities WHERE parent_facility_id = :area_id",
            "DELETE FROM facilities WHERE facility_id = :area_id",
            "DELETE FROM users WHERE user_id = :user_id",
        ):
            connection.execute(text(statement), ids)


def test_two_parallel_big_faults_do_not_suggest_each_others_room(
    committed: SimpleNamespace, monkeypatch
):
    """Each caller pauses after closing its room (`between`). If both could get there, both
    would read the other's room as still open. With the sport area locked first, the second
    caller is still waiting for that lock, the pause times out and the first goes on alone."""
    rows = committed
    room_a, room_b, room_c = rows.room_ids
    start = threading.Barrier(2)
    between = threading.Barrier(2, timeout=3)
    set_status = facilities.set_status

    def set_status_then_wait(*args, **kwargs):
        result = set_status(*args, **kwargs)
        # A broken barrier means the other caller is waiting for the lock: expected.
        with contextlib.suppress(threading.BrokenBarrierError):
            between.wait()
        return result

    monkeypatch.setattr(facilities, "set_status", set_status_then_wait)
    answers: dict[int, list[int]] = {}
    failures: list[BaseException] = []

    def report(room_id: int) -> None:
        try:
            with rows.make_session() as session:
                actor = session.get(User, rows.user_id)
                start.wait(timeout=10)
                saved = faults.report_fault(
                    session,
                    actor,
                    FaultCreate(
                        facility_id=room_id,
                        description="Su bastı",
                        severity="ORTA",
                        room_fault_degree="BUYUK",
                    ),
                )
                answers[room_id] = [room["facility_id"] for room in saved["alternative_rooms"]]
        except BaseException as error:  # noqa: BLE001 - reported to the test thread below
            failures.append(error)

    threads = [threading.Thread(target=report, args=(room,)) for room in (room_a, room_b)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)

    assert failures == []
    # The calls run one after the other. The first may still offer the other room (it was open
    # then); the second must not offer the room the first one has just closed. Without the lock
    # both offered each other's room.
    assert set(answers) == {room_a, room_b}
    first = next(room for room, seen in answers.items() if len(seen) == 2)
    second = room_b if first == room_a else room_a
    assert answers[first] == sorted([second, room_c])  # rooms are named A, B, C in id order
    assert answers[second] == [room_c]
    with rows.make_session() as check:
        statuses = dict(
            check.execute(
                select(Facility.facility_id, Facility.status).where(
                    Facility.facility_id.in_(rows.room_ids)
                )
            ).all()
        )
    assert statuses == {
        room_a: FacilityStatus.ARIZALI,
        room_b: FacilityStatus.ARIZALI,
        room_c: FacilityStatus.ACIK,
    }
