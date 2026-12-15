"""POST /auth/password/change (FR-05 first half, NFR-04, UI-5 #101)."""

import logging

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import AuditLog, User
from tests.factories import TEST_PASSWORD, make_user

CHANGE = "/api/v1/auth/password/change"
LOGIN = "/api/v1/auth/login"
ME = "/api/v1/auth/me"
NEW_PASSWORD = "Yeni-Parola-2027"


def log_in(client: TestClient, email: str, password: str = TEST_PASSWORD):
    return client.post(LOGIN, json={"email": email, "password": password})


def change(client: TestClient, current: str = TEST_PASSWORD, new: str = NEW_PASSWORD):
    return client.post(CHANGE, json={"current_password": current, "new_password": new})


def stored_hash(session: Session, user: User) -> str:
    session.expire_all()
    return session.scalar(select(User.password_hash).where(User.user_id == user.user_id))


def audit_rows(session: Session, user: User) -> list[AuditLog]:
    statement = (
        select(AuditLog)
        .where(AuditLog.action == "PASSWORD_CHANGED", AuditLog.user_id == user.user_id)
        .order_by(AuditLog.audit_id)
    )
    return list(session.scalars(statement))


@pytest.fixture
def user(client: TestClient, db_session: Session) -> User:
    user = make_user(db_session)
    assert log_in(client, user.email).status_code == 200
    return user


def test_change_succeeds_with_204_and_keeps_the_session(
    client: TestClient, db_session: Session, user: User
):
    old_hash = stored_hash(db_session, user)

    response = change(client)

    assert response.status_code == 204
    assert response.content == b""
    new_hash = stored_hash(db_session, user)
    assert new_hash != old_hash and new_hash.startswith("$2b$12$")
    assert client.get(ME).status_code == 200


def test_new_password_logs_in_and_the_old_one_does_not(
    client: TestClient, db_session: Session, user: User
):
    assert change(client).status_code == 204
    client.cookies.clear()

    assert log_in(client, user.email, TEST_PASSWORD).status_code == 401
    assert log_in(client, user.email, NEW_PASSWORD).status_code == 200


def test_change_is_audited_without_the_passwords(
    client: TestClient, db_session: Session, user: User
):
    assert change(client).status_code == 204

    rows = audit_rows(db_session, user)
    assert len(rows) == 1
    assert rows[0].entity_type == "user" and rows[0].entity_id == user.user_id
    assert TEST_PASSWORD not in str(rows[0].details)
    assert NEW_PASSWORD not in str(rows[0].details)


def test_wrong_current_password_is_400_and_changes_nothing(
    client: TestClient, db_session: Session, user: User
):
    old_hash = stored_hash(db_session, user)

    response = change(client, current="Yanlis-Parola-1")

    assert response.status_code == 400
    body = response.json()["error"]
    assert body["code"] == "VALIDATION_ERROR"
    assert body["message"] == "Mevcut parola hatalı."
    assert body["details"]["fields"] == {"current_password": "Mevcut parola hatalı."}
    assert stored_hash(db_session, user) == old_hash
    assert audit_rows(db_session, user) == []


@pytest.mark.parametrize(
    ("new", "message"),
    [
        ("Kisa-1", "En az 8 karakter olmalıdır."),
        ("SadeceHarfler", "Parola en az bir harf ve bir rakam içermelidir."),
        ("1234567890", "Parola en az bir harf ve bir rakam içermelidir."),
        ("a1" + "ş" * 40, "Parola çok uzun (en fazla 72 bayt)."),
    ],
)
def test_weak_new_password_is_400(
    client: TestClient, db_session: Session, user: User, new: str, message: str
):
    old_hash = stored_hash(db_session, user)

    response = change(client, new=new)

    assert response.status_code == 400
    assert response.json()["error"]["details"]["fields"] == {"new_password": message}
    assert stored_hash(db_session, user) == old_hash


def test_same_password_as_the_current_one_is_409(
    client: TestClient, db_session: Session, user: User
):
    old_hash = stored_hash(db_session, user)

    response = change(client, new=TEST_PASSWORD)

    assert response.status_code == 409
    assert response.json()["error"]["message"] == "Yeni parola eskisiyle aynı olamaz."
    assert stored_hash(db_session, user) == old_hash


def test_without_a_session_is_401(client: TestClient):
    response = change(client)

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_passwords_never_leave_the_change(
    client: TestClient,
    db_session: Session,
    user: User,
    caplog: pytest.LogCaptureFixture,
):
    caplog.set_level(logging.DEBUG)

    responses = [change(client, current="Yanlis-Parola-1"), change(client, new=TEST_PASSWORD)]
    responses.append(change(client))

    for response in responses:
        for secret in (TEST_PASSWORD, NEW_PASSWORD, "Yanlis-Parola-1"):
            assert secret not in response.text
        assert "$2b$" not in response.text
    for secret in (TEST_PASSWORD, NEW_PASSWORD, "Yanlis-Parola-1"):
        assert secret not in caplog.text
