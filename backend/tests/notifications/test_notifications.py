"""Notification center (P3-K3): own notifications, role alerts, read status, session time."""

from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.core.alerts import VISIBLE_ALERT_TYPES
from app.core.models import AlertStatus, AlertType, RoleName
from app.modules.notifications import service
from app.modules.notifications.models import Notification
from tests.clients import ApiClient
from tests.factories import make_alert, make_member, make_notification, make_user

URL = "/api/v1/notifications"


def listing(client: ApiClient) -> dict:
    response = client.get(URL)
    assert response.status_code == 200, response.text
    return response.json()


# --- notify_user ------------------------------------------------------------------------------


def test_notify_user_reaches_the_bell(client_as, db_session: Session):
    member = make_member(db_session)
    service.notify_user(
        db_session,
        member.user_id,
        " Randevunuz ertelendi ",
        "Yeni saat 19.00.",
        entity_type="reservation",
        entity_id=7,
    )

    body = listing(client_as(user=member))

    assert body["unread_count"] == 1
    item = body["items"][0]
    assert item.pop("created_at").endswith("Z")
    assert item == {
        "source": "notification",
        "id": item["id"],
        "alert_type": None,
        "title": "Randevunuz ertelendi",
        "message": "Yeni saat 19.00.",
        "entity_type": "reservation",
        "entity_id": 7,
        "is_read": False,
    }


def test_notify_user_belongs_to_the_callers_transaction(db_session: Session):
    member = make_member(db_session)
    savepoint = db_session.begin_nested()
    service.notify_user(db_session, member.user_id, "Başlık", "Mesaj")
    assert db_session.query(Notification).count() == 1

    savepoint.rollback()

    assert db_session.query(Notification).count() == 0


@pytest.mark.parametrize(
    ("title", "message", "entity"),
    [
        (" ", "Mesaj", {}),
        ("x" * 151, "Mesaj", {}),
        ("Başlık", " ", {}),
        ("Başlık", "x" * 501, {}),
        ("Başlık", "Mesaj", {"entity_type": "reservation"}),
        ("Başlık", "Mesaj", {"entity_id": 1}),
    ],
)
def test_notify_user_rejects_bad_input(db_session: Session, title, message, entity):
    with pytest.raises(ValueError):
        service.notify_user(db_session, 1, title, message, **entity)


# --- Who sees what ----------------------------------------------------------------------------


def test_a_user_never_sees_or_changes_another_users_notification(client_as, db_session: Session):
    foreign = make_notification(db_session, make_member(db_session))
    for user in (make_member(db_session), make_user(db_session, RoleName.YONETICI)):
        client = client_as(user=user)

        assert listing(client) == {"items": [], "unread_count": 0}
        assert client.patch(f"{URL}/{foreign.notification_id}/read").status_code == 404
        assert client.patch(f"{URL}/read-all").status_code == 204

    db_session.refresh(foreign)
    assert foreign.is_read is False
    assert foreign.read_at is None


@pytest.mark.parametrize("role", list(RoleName))
def test_each_role_sees_the_open_alerts_of_its_own_types(client_as, db_session, role: RoleName):
    alerts = {alert_type: make_alert(db_session, alert_type) for alert_type in AlertType}
    make_alert(db_session, AlertType.DUSUK_STOK, status=AlertStatus.COZULDU)
    client = client_as(user=make_user(db_session, role))

    body = listing(client)

    visible = VISIBLE_ALERT_TYPES[role]
    assert {item["alert_type"] for item in body["items"]} == {str(t) for t in visible}
    assert body["unread_count"] == len(body["items"]) == len(visible)
    for alert_type, alert in alerts.items():
        expected = 403 if role == RoleName.UYE else 204 if alert_type in visible else 404
        assert client.patch(f"/api/v1/alerts/{alert.alert_id}/read").status_code == expected


def test_alerts_point_to_their_record(yonetici_client: ApiClient, db_session: Session):
    stock = make_alert(db_session, AlertType.DUSUK_STOK)
    late = make_alert(db_session, AlertType.IADE_GECIKTI)
    plan = make_alert(db_session, AlertType.BAKIM_GECIKTI)

    targets = {
        (item["entity_type"], item["entity_id"]) for item in listing(yonetici_client)["items"]
    }

    assert targets == {
        ("equipment", stock.equipment_id),
        ("assignment", late.assignment_id),
        ("maintenance_plan", plan.plan_id),
    }


# --- Order, limit, read status ----------------------------------------------------------------


def test_both_kinds_are_mixed_newest_first(yonetici_client: ApiClient, db_session: Session):
    start = datetime(2027, 1, 4, 9)
    user = yonetici_client.user
    make_notification(db_session, user, title="eski", created_at=start)
    make_alert(db_session, message="orta", created_at=start + timedelta(hours=1))
    make_notification(db_session, user, title="yeni", created_at=start + timedelta(hours=2))

    items = listing(yonetici_client)["items"]

    assert [item["title"] or item["message"] for item in items] == ["yeni", "orta", "eski"]


def test_the_list_is_limited_but_the_counter_is_not(client_as, db_session: Session):
    member = make_member(db_session)
    for _ in range(service.LIST_LIMIT + 2):
        make_notification(db_session, member)

    body = listing(client_as(user=member))

    assert len(body["items"]) == service.LIST_LIMIT
    assert body["unread_count"] == service.LIST_LIMIT + 2


def test_reading_one_lowers_the_counter_and_keeps_the_first_read_time(
    client_as, db_session: Session
):
    member = make_member(db_session)
    first = make_notification(db_session, member)
    make_notification(db_session, member)
    client = client_as(user=member)

    assert client.patch(f"{URL}/{first.notification_id}/read").status_code == 204
    db_session.refresh(first)
    read_at = first.read_at
    assert client.patch(f"{URL}/{first.notification_id}/read").status_code == 204

    db_session.refresh(first)
    assert (first.is_read, first.read_at) == (True, read_at)
    assert read_at is not None
    assert listing(client)["unread_count"] == 1


def test_read_all_resets_the_counter_and_touches_only_what_the_role_sees(
    depo_client: ApiClient, db_session: Session
):
    make_notification(db_session, depo_client.user)
    stock = make_alert(db_session, AlertType.DUSUK_STOK)
    maintenance = make_alert(db_session, AlertType.BAKIM_GECIKTI)
    solved = make_alert(db_session, AlertType.DUSUK_STOK, status=AlertStatus.COZULDU)
    assert listing(depo_client)["unread_count"] == 2

    assert depo_client.patch(f"{URL}/read-all").status_code == 204

    body = listing(depo_client)
    assert body["unread_count"] == 0
    assert [item["is_read"] for item in body["items"]] == [True, True]
    for alert, status in (
        (stock, AlertStatus.OKUNDU),
        (maintenance, AlertStatus.ACIK),
        (solved, AlertStatus.COZULDU),
    ):
        db_session.refresh(alert)
        assert alert.status == status


def test_a_solved_alert_stays_solved_when_it_is_read(depo_client: ApiClient, db_session: Session):
    alert = make_alert(db_session, AlertType.DUSUK_STOK, status=AlertStatus.COZULDU)

    assert depo_client.patch(f"/api/v1/alerts/{alert.alert_id}/read").status_code == 204

    db_session.refresh(alert)
    assert alert.status == AlertStatus.COZULDU


# --- Session time -----------------------------------------------------------------------------


def test_polling_the_bell_does_not_extend_the_session(depo_client: ApiClient):
    """The bell asks every 60 s; if that renewed the cookie, idle users would never log out."""
    assert "set-cookie" not in depo_client.get(URL).headers
    assert "set-cookie" in depo_client.patch(f"{URL}/read-all").headers
