"""Session: /auth/me, /auth/logout, sliding 30-minute expiry (AT-NFR-05), BR-16 (M1-KUS-04)."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import AuditLog, RoleName
from app.core.security import SESSION_COOKIE, create_session_token
from app.core.time import frozen_time
from tests.factories import TEST_PASSWORD, make_user, role_id

ME = "/api/v1/auth/me"
LOGOUT = "/api/v1/auth/logout"
T0 = datetime(2026, 12, 8, 9, 0, tzinfo=UTC)

UNAUTHENTICATED = {
    "error": {
        "code": "UNAUTHENTICATED",
        "message": "Oturumunuz sona erdi. Lütfen tekrar giriş yapın.",
    }
}


def log_in(client: TestClient, email: str) -> None:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": TEST_PASSWORD})
    assert response.status_code == 200, response.text


def test_me_without_a_session_is_401(client: TestClient):
    response = client.get(ME)

    assert response.status_code == 401
    assert response.json() == UNAUTHENTICATED


def test_me_returns_identity_and_role(client: TestClient, db_session: Session):
    user = make_user(db_session, RoleName.TEKNIK_PERSONEL, full_name="Zeynep Arslan")
    log_in(client, user.email)

    response = client.get(ME)

    assert response.status_code == 200
    assert response.json() == {
        "user_id": user.user_id,
        "full_name": "Zeynep Arslan",
        "email": user.email,
        "role": {"role_id": user.role_id, "role_name": "TEKNIK_PERSONEL"},
        "privacy_notice_required": False,  # only members (#178)
    }


# --- NFR-05: 30 minutes of inactivity -----------------------------------------------------------


def test_session_ends_after_31_idle_minutes(client: TestClient, db_session: Session):
    user = make_user(db_session)
    with frozen_time(T0):
        log_in(client, user.email)

    with frozen_time(T0 + timedelta(minutes=29, seconds=59)):
        still_valid = client.get(ME).status_code
    # The request above refreshed the session; idle 31 minutes after it:
    with frozen_time(T0 + timedelta(minutes=29, seconds=59) + timedelta(minutes=31)):
        expired = client.get(ME)

    assert still_valid == 200
    assert expired.status_code == 401
    assert expired.json() == UNAUTHENTICATED


def test_activity_keeps_the_session_alive_beyond_30_minutes(
    client: TestClient, db_session: Session
):
    user = make_user(db_session)
    with frozen_time(T0):
        log_in(client, user.email)

    statuses = []
    for minutes in (20, 40, 60, 80):  # each request within 30 minutes of the previous one
        with frozen_time(T0 + timedelta(minutes=minutes)):
            statuses.append(client.get(ME).status_code)

    assert statuses == [200, 200, 200, 200]


def test_every_authenticated_response_refreshes_the_cookie(client: TestClient, db_session: Session):
    user = make_user(db_session)
    with frozen_time(T0):
        log_in(client, user.email)
    with frozen_time(T0 + timedelta(minutes=10)):
        response = client.get(ME)

    cookie = [h for h in response.headers.get_list("set-cookie") if h.startswith("stets_session=")]
    assert len(cookie) == 1
    assert "max-age=1800" in cookie[0].lower() and "httponly" in cookie[0].lower()
    token = cookie[0].split(";")[0].split("=", 1)[1]
    claims = jwt.decode(token, options={"verify_signature": False})
    assert claims["exp"] == int((T0 + timedelta(minutes=40)).timestamp())
    assert (claims["sub"], claims["role"]) == (str(user.user_id), "YONETICI")


def test_an_unauthenticated_response_sets_no_cookie(client: TestClient):
    assert "set-cookie" not in client.get(ME).headers


@pytest.mark.parametrize(
    "token",
    [
        "garbage",
        jwt.encode(
            {"sub": "1", "role": "YONETICI", "iat": 1, "exp": 4102444800},
            "a-different-secret-of-sufficient-length",
            algorithm="HS256",
        ),
        jwt.encode({"sub": "1", "role": "YONETICI", "iat": 1, "exp": 4102444800}, None, "none"),
    ],
    ids=["garbage", "wrong-secret", "alg-none"],
)
def test_forged_tokens_are_rejected(client: TestClient, token: str):
    client.cookies.set(SESSION_COOKIE, token)

    assert client.get(ME).status_code == 401


def test_token_of_a_deleted_or_unknown_user_is_rejected(client: TestClient):
    client.cookies.set(SESSION_COOKIE, create_session_token(987654321, "YONETICI"))

    assert client.get(ME).status_code == 401


# --- BR-16: passive user loses access on the next request ---------------------------------------


def test_passivated_user_gets_401_on_the_next_request(client: TestClient, db_session: Session):
    user = make_user(db_session)
    log_in(client, user.email)
    assert client.get(ME).status_code == 200

    user.is_active = False
    db_session.flush()

    response = client.get(ME)
    assert response.status_code == 401
    assert response.json() == UNAUTHENTICATED


def test_user_is_reloaded_so_a_role_change_applies_immediately(
    client: TestClient, db_session: Session
):
    user = make_user(db_session, RoleName.DEPO_SORUMLUSU)
    log_in(client, user.email)

    user.role_id = role_id(db_session, RoleName.TEKNIK_PERSONEL)
    db_session.flush()
    db_session.expire(user)

    assert client.get(ME).json()["role"]["role_name"] == "TEKNIK_PERSONEL"


# --- Logout --------------------------------------------------------------------------------------


def test_logout_clears_the_cookie_and_is_audited(client: TestClient, db_session: Session):
    user = make_user(db_session)
    log_in(client, user.email)

    response = client.post(LOGOUT)

    assert response.status_code == 204
    assert response.content == b""
    cookies = [h for h in response.headers.get_list("set-cookie") if h.startswith("stets_session=")]
    assert len(cookies) == 1  # only the deletion, no refreshed session
    assert 'stets_session=""' in cookies[0] and "max-age=0" in cookies[0].lower()
    assert client.get(ME).status_code == 401
    actions = db_session.scalars(
        select(AuditLog.action).where(AuditLog.user_id == user.user_id).order_by(AuditLog.audit_id)
    ).all()
    assert actions == ["LOGIN_SUCCESS", "LOGOUT"]


def test_logout_without_a_session_is_401(client: TestClient):
    assert client.post(LOGOUT).status_code == 401
