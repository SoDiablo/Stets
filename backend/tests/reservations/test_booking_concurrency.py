"""P3-H1 (#121): simultaneous bookings on real, separate connections."""

import threading
from collections.abc import Iterator
from datetime import timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import ConflictError
from app.core.models import RoleName, User
from app.core.time import today_local
from app.modules.facilities.facilities.models import AreaType
from app.modules.reservations import equipment, repository, service
from app.modules.reservations.models import Reservation
from app.modules.reservations.schemas import ReservationCreate
from app.modules.reservations.slots import SLOT_LENGTH, local_to_utc
from app.modules.subscriptions import service as subscriptions
from tests.factories import (
    make_area_equipment_limit,
    make_equipment,
    make_facility,
    make_member,
    make_person,
    make_user,
)

WAIT = 20


@pytest.fixture
def rows(migrated_engine: Engine) -> Iterator[SimpleNamespace]:
    make_session = sessionmaker(bind=migrated_engine, autoflush=False, expire_on_commit=False)
    with make_session() as session:
        people = [make_person(session) for _ in range(2)]
        members = [make_member(session, person) for person in people]
        staff = make_user(session, RoleName.TEKNIK_PERSONEL)
        courts = [make_facility(session, area_type=AreaType.TENIS) for _ in range(2)]
        session.commit()
        found = SimpleNamespace(
            make_session=make_session,
            members=[m.user_id for m in members],
            staff=staff.user_id,
            courts=[c.facility_id for c in courts],
            slot=local_to_utc(today_local() + timedelta(days=2)) + 18 * SLOT_LENGTH,
        )
        persons = [p.person_id for p in people]
    yield found
    with migrated_engine.begin() as connection:
        for statement, ids in (
            ("DELETE FROM audit_logs WHERE user_id IN :ids", [*found.members, found.staff]),
            ("DELETE FROM notifications WHERE user_id IN :ids", found.members),
            ("DELETE FROM reservations WHERE facility_id IN :ids", found.courts),
            ("DELETE FROM facilities WHERE facility_id IN :ids", found.courts),
            ("DELETE FROM users WHERE user_id IN :ids", [*found.members, found.staff]),
            ("DELETE FROM persons WHERE person_id IN :ids", persons),
        ):
            connection.execute(text(statement), {"ids": tuple(ids)})


def book(rows, actor_id: int, court: int, barrier: threading.Barrier | None = None):
    with rows.make_session() as session:
        actor = session.get(User, actor_id)  # takes the read snapshot, like the login check
        if barrier:
            barrier.wait(WAIT)
        body = ReservationCreate(facility_id=court, starts_at=service.to_iso_utc(rows.slot))
        return service.create_reservation(session, actor, body)


def run_together(*jobs) -> list:
    results: list = [None] * len(jobs)

    def run(index: int, job) -> None:
        try:
            results[index] = job()
        except Exception as error:
            results[index] = error

    threads = [threading.Thread(target=run, args=item) for item in enumerate(jobs)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(WAIT)
    assert not any(thread.is_alive() for thread in threads), "a booking is stuck"
    return results


def count(rows) -> int:
    with rows.make_session() as session:
        return session.scalar(select(func.count()).where(Reservation.facility_id.in_(rows.courts)))


def test_only_one_of_two_simultaneous_bookings_succeeds(rows):
    barrier = threading.Barrier(2)

    results = run_together(
        *(lambda m=m: book(rows, m, rows.courts[0], barrier) for m in rows.members)
    )

    (refused,) = [r for r in results if isinstance(r, Exception)]
    assert isinstance(refused, ConflictError)
    assert refused.message == service.SLOT_TAKEN
    assert count(rows) == 1


def test_one_member_booking_two_areas_at_once_does_not_deadlock(rows, monkeypatch):
    # The real consume_credit (P3-L1) locks the member's row; the stub does not yet.
    def locking_credit(session: Session, member_user_id: int, _reservation_id: int) -> bool:
        repository.get_user(session, member_user_id, for_update=True)
        return True

    monkeypatch.setattr(subscriptions, "consume_credit", locking_credit)
    barrier = threading.Barrier(2)

    results = run_together(
        *(lambda c=c: book(rows, rows.members[0], c, barrier) for c in rows.courts)
    )

    assert not [r for r in results if isinstance(r, Exception)], results
    assert count(rows) == 2


def test_bulk_reports_a_slot_that_was_taken_after_its_snapshot(rows):
    """The caller's transaction cannot see the other booking; the unique index still does."""
    slots = [(rows.slot + n * SLOT_LENGTH, rows.slot + (n + 1) * SLOT_LENGTH) for n in range(2)]
    with rows.make_session() as session:
        session.scalar(select(func.count(Reservation.reservation_id)))  # snapshot
        book(rows, rows.members[0], rows.courts[0])

        with pytest.raises(ConflictError) as caught:
            service.create_reservations_bulk(
                session,
                member_user_id=rows.members[1],
                facility_id=rows.courts[0],
                slots=slots,
                created_by=rows.staff,
                source="fixed_slots",
            )
        session.commit()  # even then nothing of the refused series is saved

    assert [s["starts_at"] for s in caught.value.details["taken_slots"]] == [
        service.to_iso_utc(rows.slot)
    ]
    assert count(rows) == 1


def test_the_last_item_is_assigned_to_one_of_two_simultaneous_bookings(
    rows, migrated_engine, monkeypatch
):
    """Both read stock 1 first; the stock lock must read it again."""
    with rows.make_session() as session:
        product = make_equipment(session, stock_qty=1, min_stock=0)
        make_area_equipment_limit(
            session, area_type=AreaType.TENIS, equipment_id=product.equipment_id
        )
        session.commit()
        equipment_id, category_id = product.equipment_id, product.category_id
    barrier = threading.Barrier(2)
    assign = equipment._assign

    def wait_then_assign(*args, **kwargs):
        barrier.wait(WAIT)  # both have read the item as in stock, nobody has locked it yet
        return assign(*args, **kwargs)

    monkeypatch.setattr(equipment, "_assign", wait_then_assign)

    def book_with_item(member: int, court: int):
        with rows.make_session() as session:
            actor = session.get(User, member)
            body = ReservationCreate(
                facility_id=court,
                starts_at=service.to_iso_utc(rows.slot),
                equipment=[{"equipment_id": equipment_id, "quantity": 1}],
            )
            return service.create_reservation(session, actor, body).equipment[0].status

    try:
        results = run_together(
            *(
                lambda m=member, c=court: book_with_item(m, c)
                for member, court in zip(rows.members, rows.courts, strict=True)
            )
        )
        with migrated_engine.connect() as connection:
            stock, issued = connection.execute(
                text(
                    "SELECT stock_qty, (SELECT COUNT(*) FROM assignments a WHERE a.equipment_id ="
                    " e.equipment_id) FROM equipment e WHERE equipment_id = :id"
                ),
                {"id": equipment_id},
            ).one()
        assert sorted(map(str, results)) == ["ATANDI", "BEKLIYOR"]
        assert (stock, issued) == (0, 1)
    finally:
        with migrated_engine.begin() as connection:
            for statement in (
                "DELETE FROM reservation_equipment_requests WHERE equipment_id = :id",
                "DELETE FROM area_equipment_limits WHERE equipment_id = :id",
                "DELETE FROM stock_movements WHERE equipment_id = :id",
                "DELETE FROM alerts WHERE equipment_id = :id",
                "DELETE FROM assignments WHERE equipment_id = :id",
                "DELETE FROM equipment WHERE equipment_id = :id",
            ):
                connection.execute(text(statement), {"id": equipment_id})
            connection.execute(
                text("DELETE FROM categories WHERE category_id = :id"), {"id": category_id}
            )
