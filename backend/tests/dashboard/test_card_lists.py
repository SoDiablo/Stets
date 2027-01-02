"""#192: the list a dashboard card opens shows exactly the records the card counts."""

from datetime import timedelta
from decimal import Decimal

import pytest

from app.core.models import AlertType, RoleName
from app.core.time import today_local, utc_now
from app.modules.assignments.models import AssignmentStatus
from app.modules.facilities.faults.models import FaultStatus
from app.modules.reservations.models import EquipmentRequestStatus, ReservationStatus
from app.modules.subscriptions.models import PaymentStatus, SubscriptionStatus
from tests.factories import (
    make_alert,
    make_assignment,
    make_equipment,
    make_fault_report,
    make_maintenance_plan,
    make_reservation,
    make_reservation_equipment_request,
    make_subscription,
)

API = "/api/v1"


@pytest.fixture
def records(db_session):
    today, now = today_local(), utc_now()
    for stock_qty in (0, 2, 5, 9):
        make_equipment(db_session, stock_qty=stock_qty, min_stock=5)
    plenty = {"stock_qty": 50, "min_stock": 1}
    equipment = make_equipment(db_session, **plenty)
    make_equipment(db_session, serial=True)
    for status in AssignmentStatus:
        past = status == AssignmentStatus.GECIKMIS
        make_assignment(
            db_session,
            equipment,
            status=status,
            issue_date=today - timedelta(days=9),
            due_date=today + timedelta(days=-1 if past else 1),
        )
    for status in FaultStatus:
        make_fault_report(db_session, equipment, status=status)
    for days in (-1, 0, 3, 4):
        make_maintenance_plan(db_session, next_date=today + timedelta(days=days))
    make_maintenance_plan(db_session, next_date=today, is_active=False)
    for status in ReservationStatus:
        make_reservation(db_session, status=status, starts_at=now, ends_at=now + timedelta(hours=1))
    for days in (-3, 3):
        start = now + timedelta(days=days)
        make_reservation(
            db_session,
            status=ReservationStatus.ERTELENDI,
            starts_at=start,
            ends_at=start + timedelta(hours=1),
        )


def test_the_list_of_a_card_has_as_many_rows_as_the_card_says(client_as, records):
    client, today = client_as(RoleName.YONETICI), today_local().isoformat()
    summary = client.get(f"{API}/dashboard/summary").json()
    counts = summary | summary["role_counts"]

    def total(path: str, **params) -> int:
        response = client.get(f"{API}{path}", params=params)
        assert response.status_code == 200, response.text
        return response.json()["total"]

    assert total("/equipment", status="AKTIF", low_stock=True) == counts["low_stock_products"] == 3
    assert total("/assignments", open_only=True) == counts["active_assignments"] == 2
    assert total("/assignments", overdue_only=True) == counts["overdue_assignments"] == 1
    assert total("/faults", open_only=True) == counts["open_faults"] == len(FaultStatus) - 2
    due = counts["upcoming_maintenance"] + counts["overdue_maintenance"]
    assert total("/maintenance-plans", is_active=True, due_within_days=3) == due == 3
    held = total("/reservations", day=today, valid_only=True)
    assert held == counts["todays_reservations"] == len(ReservationStatus) - 2
    postponed = total("/reservations", day=today, and_later=True, status="ERTELENDI")
    assert postponed == counts["postponed_reservations"] == 2


def test_late_payments_count_closed_subscriptions_that_still_owe(client_as, db_session):
    def sold(days_ago: int, **values) -> int:
        start = today_local() - timedelta(days=days_ago)
        values = {"price": Decimal("1000.00"), "starts_on": start} | values
        return make_subscription(db_session, **values).subscription_id

    closed = {"status": SubscriptionStatus.KAPANDI, "closed_at": utc_now()}
    paid = {"payment_status": PaymentStatus.ODENDI, "paid_at": utc_now()}
    owing = {sold(10), sold(40, **closed)}
    sold(3)  # the last day to pay
    sold(10, **paid)
    sold(40, **closed, **paid)
    client = client_as(RoleName.YONETICI)

    card = client.get(f"{API}/subscription-payments/summary").json()["late_count"]
    page = client.get(f"{API}/subscription-payments", params={"state": "GECIKTI"}).json()

    assert card == page["total"] == len(page["items"]) == 2
    assert {row["subscription_id"] for row in page["items"]} == owing


def test_pending_equipment_requests_include_assigned_ones_with_an_unseen_note(
    client_as, db_session
):
    start = utc_now() + timedelta(days=1)

    def ask(status: EquipmentRequestStatus, **values) -> int:
        booked = make_reservation(db_session, starts_at=start, ends_at=start + timedelta(hours=1))
        return make_reservation_equipment_request(
            db_session, booked, status=status, **values
        ).request_id

    waiting = {
        ask(EquipmentRequestStatus.BEKLIYOR),
        ask(EquipmentRequestStatus.BEKLIYOR, note="2"),
        ask(EquipmentRequestStatus.ATANDI, note="Notu görülmedi"),
    }
    ask(EquipmentRequestStatus.ATANDI, note="Notu görüldü", decided_at=utc_now())
    ask(EquipmentRequestStatus.REDDEDILDI)
    for role in (RoleName.YONETICI, RoleName.DEPO_SORUMLUSU):
        client = client_as(role)
        counts = client.get(f"{API}/dashboard/summary").json()["role_counts"]
        page = client.get(f"{API}/reservations/equipment-requests").json()

        assert counts["pending_equipment_requests"] == page["total"] == len(page["items"]) == 3
        assert {row["request_id"] for row in page["items"]} == waiting


def test_a_recent_alert_names_the_record_it_opens(client_as, db_session):
    alert = make_alert(db_session, AlertType.DUSUK_STOK)

    shown = client_as(RoleName.YONETICI).get(f"{API}/dashboard/summary").json()["recent_alerts"][0]

    assert (shown["entity_type"], shown["entity_id"]) == ("equipment", alert.equipment_id)
    assert shown["is_read"] is False
