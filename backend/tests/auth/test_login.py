"""POST /auth/login — AT-FR-01, AT-FR-02, AT-BR-16 (login part), AT-NFR-04 (M1-KUS-04)."""

import logging
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import AuditLog, RoleName, User
from app.core.time import frozen_time
from tests.factories import TEST_PASSWORD, make_user

LOGIN = "/api/v1/auth/login"
T0 = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)  # 12:00 in Istanbul

INVALID_CREDENTIALS = {
    "error": {"code": "INVALID_CREDENTIALS", "message": "E-posta adresi veya parola hatalı."}
}


def login(client: TestClient, email: str, password: str = TEST_PASSWORD):
    return client.post(LOGIN, json={"email": email, "password": password})


def audit_rows(session: Session, **filters: object) -> list[AuditLog]:
    statement = select(AuditLog).filter_by(**filters).order_by(AuditLog.audit_id)
    return list(session.scalars(statement))


def session_cookie_header(response) -> str:
    headers = [h for h in response.headers.get_list("set-cookie") if h.startswith("stets_session=")]
    assert len(headers) == 1, headers
    return headers[0]


# --- FR-01: login ----------------------------------------------------------------------------


@pytest.mark.parametrize("role", list(RoleName))
def test_each_role_logs_in_and_gets_the_user_object(
    client: TestClient, db_session: Session, role: RoleName
):
    user = make_user(db_session, role, full_name="Ayşe Yılmaz")

    response = login(client, user.email)

    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "user_id",
        "full_name",
        "email",
        "role",
        "is_active",
        "locked_until",
        "privacy_notice_required",
        "created_at",
    }
    assert body["user_id"] == user.user_id
    assert body["full_name"] == "Ayşe Yılmaz"
    assert body["role"] == {"role_id": user.role_id, "role_name": role.value}
    assert body["is_active"] is True and body["locked_until"] is None
    assert body["created_at"].endswith("Z")


def test_session_cookie_is_httponly_secure_strict_and_30_minutes(
    client: TestClient, db_session: Session
):
    user = make_user(db_session)

    cookie = session_cookie_header(login(client, user.email)).lower()

    assert "httponly" in cookie
    assert "secure" in cookie
    assert "samesite=strict" in cookie
    assert "max-age=1800" in cookie
    assert "path=/" in cookie


@pytest.mark.parametrize(
    "typed", ["YONETICI@TEST.LOCAL", "  Yonetici@Test.Local ", "yonetici@test.local"]
)
def test_email_is_case_insensitive_including_capital_i(
    client: TestClient, db_session: Session, typed: str
):
    # Under utf8mb4_turkish_ci "I" is the capital of dotless "ı", so the database alone would
    # not match "YONETICI" with "yonetici"; the service lower-cases first.
    make_user(db_session, email="yonetici@test.local")

    assert login(client, typed).status_code == 200


def test_wrong_password_and_unknown_email_give_the_same_401(
    client: TestClient, db_session: Session
):
    user = make_user(db_session)

    wrong_password = login(client, user.email, "yanlis-parola")
    unknown_email = login(client, "kimse@test.local")

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json() == unknown_email.json() == INVALID_CREDENTIALS
    assert "set-cookie" not in wrong_password.headers
    assert "set-cookie" not in unknown_email.headers


def test_success_and_failures_are_audited(client: TestClient, db_session: Session):
    user = make_user(db_session)

    login(client, "KIMSE@test.local", "x")
    login(client, user.email, "yanlis-parola")
    login(client, user.email)

    unknown = audit_rows(db_session, action="LOGIN_FAILED", user_id=None)
    assert [(row.entity_type, row.entity_id, row.details) for row in unknown] == [
        ("user", None, {"email": "kimse@test.local", "reason": "UNKNOWN_EMAIL"})
    ]
    rows = audit_rows(db_session, user_id=user.user_id)
    assert [(row.action, row.details) for row in rows] == [
        ("LOGIN_FAILED", {"reason": "WRONG_PASSWORD", "failed_attempts": 1}),
        ("LOGIN_SUCCESS", None),
    ]
    assert {row.ip_address for row in rows} == {"testclient"}


def test_missing_fields_are_rejected_in_turkish(client: TestClient):
    response = client.post(LOGIN, json={"email": ""})

    assert response.status_code == 400
    assert response.json()["error"]["details"]["fields"] == {
        "email": "En az 1 karakter olmalıdır.",
        "password": "Bu alan zorunludur.",
    }


def test_over_long_password_is_a_normal_failure_not_a_crash(
    client: TestClient, db_session: Session
):
    # bcrypt itself raises for more than 72 bytes; the login must answer 401, not 500.
    user = make_user(db_session)

    response = login(client, user.email, "ş" * 100)

    assert response.status_code == 401
    assert response.json() == INVALID_CREDENTIALS


# --- FR-02: lock-out -------------------------------------------------------------------------


def test_three_wrong_attempts_lock_the_account_for_15_minutes(
    client: TestClient, db_session: Session
):
    user = make_user(db_session)

    with frozen_time(T0):
        first = login(client, user.email, "yanlis-1")
        second = login(client, user.email, "yanlis-2")
        third = login(client, user.email, "yanlis-3")

    assert (first.status_code, second.status_code) == (401, 401)
    assert third.status_code == 423
    assert third.json() == {
        "error": {
            "code": "ACCOUNT_LOCKED",
            "message": "Hesabınız geçici olarak kilitlendi. 3 hatalı deneme yapıldı. "
            "15 dakika sonra tekrar deneyin.",
            "details": {"locked_until": "2026-12-08T09:15:00Z", "remaining_minutes": 15},
        }
    }
    db_session.refresh(user)
    assert user.failed_attempts == 3
    assert user.locked_until == datetime(2026, 12, 8, 9, 15)
    locked = audit_rows(db_session, action="ACCOUNT_LOCKED", user_id=user.user_id)
    assert [row.details for row in locked] == [{"locked_until": "2026-12-08T09:15:00Z"}]


def lock(client: TestClient, email: str) -> None:
    with frozen_time(T0):
        for attempt in range(3):
            login(client, email, f"yanlis-{attempt}")


def test_correct_password_during_the_lock_still_gets_423(client: TestClient, db_session: Session):
    user = make_user(db_session)
    lock(client, user.email)

    with frozen_time(T0 + timedelta(minutes=14, seconds=1)):
        response = login(client, user.email)

    assert response.status_code == 423
    assert response.json()["error"]["details"]["remaining_minutes"] == 1
    assert "1 dakika sonra" in response.json()["error"]["message"]
    assert "set-cookie" not in response.headers
    assert audit_rows(db_session, action="LOGIN_FAILED", user_id=user.user_id)[-1].details == {
        "reason": "ACCOUNT_LOCKED"
    }


def test_login_works_again_after_15_minutes_and_resets_the_counter(
    client: TestClient, db_session: Session
):
    user = make_user(db_session)
    lock(client, user.email)

    with frozen_time(T0 + timedelta(minutes=15)):
        response = login(client, user.email)

    assert response.status_code == 200
    db_session.refresh(user)
    assert (user.failed_attempts, user.locked_until) == (0, None)


def test_after_the_lock_runs_out_the_user_gets_three_fresh_attempts(
    client: TestClient, db_session: Session
):
    user = make_user(db_session)
    lock(client, user.email)

    with frozen_time(T0 + timedelta(minutes=16)):
        first = login(client, user.email, "yanlis")
        second = login(client, user.email, "yanlis")
        third = login(client, user.email, "yanlis")

    assert [first.status_code, second.status_code, third.status_code] == [401, 401, 423]


def test_success_resets_the_failed_attempt_counter(client: TestClient, db_session: Session):
    user = make_user(db_session)

    login(client, user.email, "yanlis")
    login(client, user.email, "yanlis")
    assert login(client, user.email).status_code == 200
    login(client, user.email, "yanlis")
    response = login(client, user.email, "yanlis")

    # Only 2 consecutive failures since the success: not locked.
    assert response.status_code == 401
    db_session.refresh(user)
    assert user.failed_attempts == 2


def test_failures_of_one_user_do_not_lock_another(client: TestClient, db_session: Session):
    victim = make_user(db_session)
    other = make_user(db_session)

    lock(client, victim.email)

    with frozen_time(T0):
        assert login(client, other.email).status_code == 200


# --- BR-16: passive users --------------------------------------------------------------------


def test_passive_user_cannot_log_in(client: TestClient, db_session: Session):
    user = make_user(db_session, is_active=False)

    response = login(client, user.email)

    assert response.status_code == 403
    assert response.json() == {
        "error": {"code": "ACCOUNT_INACTIVE", "message": "Hesabınız pasif durumdadır."}
    }
    assert "set-cookie" not in response.headers
    assert audit_rows(db_session, user_id=user.user_id)[-1].details == {
        "reason": "ACCOUNT_INACTIVE"
    }


def test_passive_status_is_not_revealed_without_the_correct_password(
    client: TestClient, db_session: Session
):
    user = make_user(db_session, is_active=False)

    response = login(client, user.email, "yanlis-parola")

    assert response.status_code == 401
    assert response.json() == INVALID_CREDENTIALS


# --- NFR-04: password never stored or shown in plain text --------------------------------------


def test_plain_password_never_leaves_the_login(
    client: TestClient, db_session: Session, caplog: pytest.LogCaptureFixture
):
    caplog.set_level(logging.DEBUG)
    secret = "Cok-Gizli-Parola-77"
    user = make_user(db_session, password=secret)

    responses = [
        login(client, user.email, secret),
        login(client, user.email, secret + "x"),
        login(client, "kimse@test.local", secret),
    ]

    stored = db_session.scalar(select(User.password_hash).where(User.user_id == user.user_id))
    assert stored.startswith("$2b$12$") and secret not in stored
    for response in responses:
        assert secret not in response.text
        assert "password" not in response.text and "$2b$" not in response.text
    for row in audit_rows(db_session):
        assert secret not in str(row.details)
    assert secret not in caplog.text
