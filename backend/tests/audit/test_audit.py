from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.models import AuditLog
from tests.clients import ApiClient
from tests.factories import make_audit_log, make_user

URL = "/api/v1/audit-logs"


def test_audit_roles_and_anonymous_access(
    yonetici_client: ApiClient,
    depo_client: ApiClient,
    teknik_client: ApiClient,
    client: ApiClient,
):
    assert yonetici_client.get(URL).status_code == 200
    assert depo_client.get(URL).status_code == 403
    assert teknik_client.get(URL).status_code == 403
    assert client.get(URL).status_code == 401


def test_audit_is_newest_first_and_paginated(yonetici_client: ApiClient, db_session: Session):
    make_audit_log(
        db_session, action="LOGIN_SUCCESS", created_at=datetime(2026, 12, 1, 9, tzinfo=UTC)
    )
    make_audit_log(db_session, action="LOGOUT", created_at=datetime(2026, 12, 2, 9, tzinfo=UTC))
    db_session.add(
        AuditLog(
            user_id=None,
            action="LOGIN_FAILED",
            entity_type="user",
            entity_id=None,
            created_at=datetime(2026, 12, 3, 9, tzinfo=UTC),
        )
    )
    db_session.flush()

    response = yonetici_client.get(URL, params={"page": 1, "page_size": 2})

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 3
    assert body["page_size"] == 2
    assert [row["action"] for row in body["items"]] == ["LOGIN_FAILED", "LOGOUT"]
    # UTC with "Z": without it the browser shows the time 3 hours early.
    assert body["items"][0]["created_at"] == "2026-12-03T09:00:00Z"


def test_audit_filters_combine_user_action_and_date_range(
    yonetici_client: ApiClient, db_session: Session
):
    user = make_user(db_session)
    make_audit_log(
        db_session,
        user=user,
        action="STOCK_MOVEMENT_CREATED",
        entity_type="equipment",
        created_at=datetime(2026, 12, 10, tzinfo=UTC),
    )
    make_audit_log(
        db_session,
        user=user,
        action="LOGIN_SUCCESS",
        created_at=datetime(2026, 12, 11, tzinfo=UTC),
    )
    make_audit_log(
        db_session,
        action="STOCK_MOVEMENT_CREATED",
        entity_type="equipment",
        created_at=datetime(2026, 12, 12, tzinfo=UTC),
    )

    response = yonetici_client.get(
        URL,
        params={
            "user_id": user.user_id,
            "action": "STOCK_MOVEMENT_CREATED",
            "date_from": "2026-12-09T00:00:00Z",
            "date_to": "2026-12-11T23:59:59Z",
        },
    )

    assert response.status_code == 200, response.text
    items = response.json()["items"]
    assert len(items) == 1
    assert items[0]["action"] == "STOCK_MOVEMENT_CREATED"
    assert items[0]["user_id"] == user.user_id


def test_audit_rows_name_the_user_they_are_about(yonetici_client: ApiClient, db_session: Session):
    """UI-2: a row about a user carries the user's name, so the screen never shows "user #1"."""
    actor = make_user(db_session, full_name="Ayse Yilmaz")
    target = make_user(db_session, full_name="Ahmet Demir")
    make_audit_log(
        db_session,
        user=actor,
        action="USER_STATUS_CHANGED",
        entity_type="user",
        entity_id=target.user_id,
        details={"is_active": False},
        created_at=datetime(2026, 12, 1, 9, tzinfo=UTC),
    )
    make_audit_log(
        db_session,
        user=actor,
        action="STOCK_MOVEMENT_CREATED",
        entity_type="stock_movement",
        entity_id=target.user_id,  # same number, other kind of record: no user name
        details={"equipment_id": 3, "quantity": 1},
        created_at=datetime(2026, 12, 2, 9, tzinfo=UTC),
    )

    response = yonetici_client.get(URL, params={"user_id": actor.user_id})

    assert response.status_code == 200, response.text
    rows = {row["action"]: row for row in response.json()["items"]}
    assert rows["USER_STATUS_CHANGED"]["entity_label"] == "Ahmet Demir"
    assert rows["USER_STATUS_CHANGED"]["user_name"] == "Ayse Yilmaz"
    assert rows["STOCK_MOVEMENT_CREATED"]["entity_label"] is None
    assert rows["STOCK_MOVEMENT_CREATED"]["details"] == {"equipment_id": 3, "quantity": 1}


def test_audit_entity_label_is_empty_for_an_unknown_user(
    yonetici_client: ApiClient, db_session: Session
):
    db_session.add(
        AuditLog(
            user_id=None,
            action="LOGIN_FAILED",
            entity_type="user",
            entity_id=None,
            details={"email": "x@stets.local", "reason": "UNKNOWN_EMAIL"},
            created_at=datetime(2026, 12, 3, 9, tzinfo=UTC),
        )
    )
    db_session.flush()

    response = yonetici_client.get(URL, params={"action": "LOGIN_FAILED"})

    assert response.status_code == 200, response.text
    (row,) = response.json()["items"]
    assert row["entity_label"] is None
    assert row["user_name"] is None
