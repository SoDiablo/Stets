"""#120: the reservation part of the demo data (app/demo/reservations.py). Owner: Hussam."""

from collections import Counter
from contextlib import nullcontext
from datetime import UTC, datetime, timedelta
from itertools import pairwise
from types import SimpleNamespace

import pytest
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.models import User
from app.core.pagination import PageParams
from app.core.time import frozen_time, to_local, today_local
from app.demo import __main__ as demo
from app.demo import reservations as part
from app.modules.access.models import AccessDirection, AccessLog, AccessResult
from app.modules.assignments.models import Assignment, AssignmentStatus
from app.modules.inventory.models import StockMovement
from app.modules.notifications.models import Notification
from app.modules.reservations import equipment
from app.modules.reservations.models import (
    EquipmentRequestStatus,
    Reservation,
    ReservationEquipmentRequest,
    ReservationStatus,
)
from app.modules.subscriptions import service as subscriptions
from app.modules.subscriptions.models import (
    CreditMovement,
    CreditMovementType,
    Subscription,
    SubscriptionPayment,
    SubscriptionType,
)

PASSWORD = "Demo-Parola-2026"


# 00:30, 12:00 and 23:30 in Istanbul: the data must load at any hour of the day.
@pytest.mark.parametrize("utc_hour, utc_minute", [(21, 30), (9, 0), (20, 30)])
def test_every_state_is_in_the_data(db_session: Session, utc_hour: int, utc_minute: int):
    with frozen_time(datetime(2027, 1, 4, utc_hour, utc_minute, tzinfo=UTC)):
        demo.run(db_session, PASSWORD)

    check_states(db_session)


def check_states(db_session: Session) -> None:
    states = Counter(db_session.scalars(booked(Reservation.status)))
    assert states[ReservationStatus.ERTELENDI] == 2  # the closure of Yan Saha
    assert states[ReservationStatus.GELMEDI] == 1
    assert states[ReservationStatus.TAMAMLANDI] >= 3
    assert states[ReservationStatus.AKTIF] >= 4
    assert states.total() == len(part.BOOKINGS)
    requests = Counter(db_session.scalars(select(ReservationEquipmentRequest.status)))
    assert requests == {EquipmentRequestStatus.ATANDI: 4, EquipmentRequestStatus.BEKLIYOR: 1}
    logs = Counter(db_session.execute(select(AccessLog.direction, AccessLog.result)).tuples())
    assert logs == {
        (AccessDirection.GIRIS, AccessResult.KABUL): 2,
        (AccessDirection.CIKIS, AccessResult.KABUL): 2,
    }
    assert len(equipment.list_limits(db_session)) == len(part.LIMITS)
    check_closure(db_session)
    check_fixed_hour(db_session)


def booked(column):
    """`column` of the reservations in part.BOOKINGS: all but Kerem's fixed hour."""
    return (
        select(column)
        .join(User, User.user_id == Reservation.member_user_id)
        .where(User.email != part.KEREM)
    )


def check_closure(session: Session) -> None:
    """A make-up hour and one notification, with the free Ana Saha, for both members."""
    makeup = select(User.email, CreditMovement.hours).join(
        User, User.user_id == CreditMovement.member_user_id
    )
    makeup = makeup.where(CreditMovement.movement_type == CreditMovementType.TELAFI)
    assert set(session.execute(makeup).tuples()) == {(part.BURAK, 1), (part.ONUR, 1)}
    texts = session.scalars(
        select(Notification.message).where(Notification.title == "Randevunuz ertelendi")
    ).all()
    assert len(texts) == 2 and all("Ana Saha" in text for text in texts)


def check_fixed_hour(session: Session) -> None:
    """Every week of the paid period and of the renewed one is booked for Kerem."""
    items = session.scalars(
        select(Subscription)
        .join(User, User.user_id == Subscription.member_user_id)
        .where(User.email == part.KEREM)
        .order_by(Subscription.starts_on)
    ).all()
    assert [item.subscription_type for item in items] == [SubscriptionType.SABIT_SAAT] * 2
    old, new = items
    assert new.renews_subscription_id == old.subscription_id
    assert (new.starts_on - old.ends_on).days == 1
    days = [
        to_local(at).date()
        for at in session.scalars(
            select(Reservation.starts_at)
            .where(Reservation.member_user_id == old.member_user_id)
            .order_by(Reservation.starts_at)
        )
    ]
    assert days[0] == old.starts_on and days[-1] > new.ends_on - timedelta(days=7)
    assert {(b - a).days for a, b in pairwise(days)} == {7}


# The length of the month before the base day moves the end of Kerem's first period.
@pytest.mark.parametrize("base", ["2027-01-08", "2027-02-28", "2027-03-01", "2027-03-28"])
def test_the_fixed_hour_is_renewed_on_any_day(db_session: Session, base: str):
    with frozen_time(datetime.fromisoformat(f"{base}T09:00:00+00:00")):
        demo.run(db_session, PASSWORD)
        check_states(db_session)


def test_only_onur_is_overdue_and_the_others_have_nothing_open(db_session: Session):
    demo.run(db_session, PASSWORD)
    zimmets = db_session.execute(
        select(User.email, Assignment.status).join(User, User.person_id == Assignment.person_id)
    ).tuples()

    assert Counter(zimmets) == {
        (part.BURAK, AssignmentStatus.KAPANDI): 1,
        (part.SELIN, AssignmentStatus.KAPANDI): 1,
        (part.ONUR, AssignmentStatus.GECIKMIS): 1,
        (part.ONUR, AssignmentStatus.ACIK): 1,
    }


def test_every_payment_state_is_in_the_data(db_session: Session):
    """#175: a campaign, one subscription per payment state, hours used by Selin's bookings."""
    demo.run(db_session, PASSWORD)

    page = subscriptions.payment_overview(db_session, PageParams(), subscriptions.PaymentFilters())
    rows = sorted(
        (row.member_email, row.payment_state.value, row.price, row.paid_total) for row in page.items
    )
    assert rows == [
        ("uye2@stets.local", "KISMI", 600, 300),
        ("uye3@stets.local", "GECIKTI", 1000, 0),
        ("uye4@stets.local", "ODENDI", 900, 900),
        ("uye5@stets.local", "ODEME_BEKLENIYOR", 450, 0),
        ("uye6@stets.local", "ODEME_BEKLENIYOR", 800, 0),  # the renewed period
        ("uye6@stets.local", "ODENDI", 800, 800),
        ("uye@stets.local", "ODENDI", 1000, 1000),
    ]
    selin = next(row for row in page.items if row.member_email == part.SELIN)
    detail = subscriptions.get_subscription(db_session, selin.subscription_id)
    hours = sum(1 for booking in part.BOOKINGS if booking.member == part.SELIN)
    assert (detail.remaining_hours, len(detail.notes)) == (8 - hours, 1)
    titles = Counter(db_session.scalars(select(Notification.title)))
    assert titles["Aboneliğinizin ödemesi gecikti"] == 1


def test_a_run_on_a_later_day_adds_nothing(db_session: Session):
    def counts() -> list[int | None]:
        tables = (User, Reservation, ReservationEquipmentRequest, AccessLog, StockMovement)
        tables += (Subscription, SubscriptionPayment)
        return [db_session.scalar(select(func.count()).select_from(t)) for t in tables]

    demo.run(db_session, PASSWORD)
    first = counts()
    with frozen_time(datetime.now(UTC) + timedelta(days=1)):
        demo.run(db_session, PASSWORD)

    assert counts() == first


# --- --base-date ----------------------------------------------------------------------------------


@pytest.fixture
def command(db_session, monkeypatch):
    """`python -m app.demo` on the test database."""
    monkeypatch.setattr(demo, "get_sessionmaker", lambda: lambda: nullcontext(db_session))
    monkeypatch.setattr(
        demo,
        "get_settings",
        lambda: SimpleNamespace(app_env="development", app_demo_password=SecretStr(PASSWORD)),
    )
    return lambda *argv: demo.main(list(argv))


@pytest.mark.parametrize("days", [5, -5])
def test_every_date_follows_the_base_date(command, db_session, capsys, days: int):
    base = today_local() + timedelta(days=days)

    assert command("--base-date", base.isoformat()) == 0

    check_states(db_session)
    assert part.loaded_base_date(db_session) == base
    days = {
        to_local(starts_at).date()
        for starts_at in db_session.scalars(booked(Reservation.starts_at))
    }
    assert days == {base + timedelta(days=b.day) for b in part.BOOKINGS}
    late = select(Assignment.due_date).join(User, User.person_id == Assignment.person_id)
    assert set(db_session.scalars(late.where(Assignment.status == AssignmentStatus.GECIKMIS))) == {
        base - timedelta(days=1)
    }
    entries = db_session.scalars(select(AccessLog.created_at))
    assert {to_local(at).date() for at in entries} == {
        base + timedelta(days=b.day) for b in part.BOOKINGS if b.came
    }

    total = select(func.count()).select_from(StockMovement)
    movements = db_session.scalar(total)
    bookings = db_session.scalar(select(func.count()).select_from(Reservation))
    assert command("--base-date", base.isoformat()) == 0  # again: nothing new
    assert command() == 0  # a restart of the online demo
    assert db_session.scalar(total) == movements
    assert db_session.scalar(select(func.count()).select_from(Reservation)) == bookings
    capsys.readouterr()
    assert command("--base-date", (base + timedelta(days=1)).isoformat()) == 1
    assert "Önce veritabanını sıfırlayın" in capsys.readouterr().out
    assert db_session.scalar(select(func.count()).select_from(Reservation)) == bookings


@pytest.mark.parametrize("text", ["08.01.2027", "2027-02-30", "yarın"])
def test_a_wrong_base_date_is_explained(command, capsys, text: str):
    with pytest.raises(SystemExit):
        command("--base-date", text)
    assert "Biçim YYYY-AA-GG olmalıdır" in capsys.readouterr().err
