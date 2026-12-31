"""Passwords, session tokens and the `current_user` dependency (FR-01, FR-03, BR-16, NFR-04/05).

Session (D-11, approved): a JWT (HS256) in the httpOnly cookie `stets_session`, valid for
JWT_EXPIRE_MINUTES (30). Every request authenticated by `current_user` gets a fresh cookie, so
the session ends only after 30 minutes *without* requests (sliding expiry).

    from app.core.security import current_user

    @router.get("/alerts")
    def list_alerts(user: User = Depends(current_user)): ...   # any logged-in role

A member (UYE) has one active session: login raises `users.session_version`, the token carries it as
`sv`, and an older token gets 401 (P3-K1). Staff may use several devices.

Role checks: `app.core.rbac.require_roles`.
"""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache

import bcrypt
import jwt
from fastapi import Depends, Request
from sqlalchemy.orm import Session
from starlette.datastructures import MutableHeaders
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import UnauthenticatedError
from app.core.models import RoleName, User
from app.core.time import utc_now

# Team policy (proposal P-03, approved): bcrypt cost factor 12, JWT signed with HS256.
BCRYPT_ROUNDS = 12
JWT_ALGORITHM = "HS256"
BCRYPT_MAX_BYTES = 72

SESSION_COOKIE = "stets_session"
COOKIE_PATH = "/"
# Key in the ASGI scope state where `current_user` leaves the refreshed token for the middleware.
_REFRESH_STATE_KEY = "stets.refreshed_session"


# --- E-mail addresses -------------------------------------------------------------------------


def normalize_email(email: str) -> str:
    """E-mail addresses are stored and compared lower-case (FR-01: case-insensitive login).

    Python's lower() maps ASCII `I` to `i`. The database cannot do this for us: under
    utf8mb4_turkish_ci, `I` equals `ı` (dotless), so `YONETICI@…` would not match `yonetici@…`.
    This is the one case that is compared in Python, not by the collation (D-27).
    """
    return email.strip().lower()


# --- Passwords (NFR-04) -----------------------------------------------------------------------


def hash_password(password: str) -> str:
    """Return a bcrypt hash. bcrypt accepts at most 72 bytes and raises ValueError beyond that."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode(
        "ascii"
    )


def verify_password(password: str, password_hash: str) -> bool:
    """True if `password` matches. Over-long input (> 72 bytes) never matches instead of raising."""
    encoded = password.encode("utf-8")
    if len(encoded) > BCRYPT_MAX_BYTES:
        return False
    return bcrypt.checkpw(encoded, password_hash.encode("ascii"))


def check_new_password(value: str) -> str:
    """Rule for a password the user chooses: at most 72 bytes, a letter and a digit (UI-5)."""
    if len(value.encode("utf-8")) > BCRYPT_MAX_BYTES:
        raise ValueError("Parola çok uzun (en fazla 72 bayt).")
    if not any(char.isalpha() for char in value) or not any(char.isdigit() for char in value):
        raise ValueError("Parola en az bir harf ve bir rakam içermelidir.")
    return value


@lru_cache
def dummy_password_hash() -> str:
    """A hash to verify against when the e-mail is unknown, so the response takes as long."""
    return hash_password("stets-dummy-password-never-matches")


# --- Session token ----------------------------------------------------------------------------


@dataclass(frozen=True)
class SessionClaims:
    user_id: int
    role: str
    issued_at: datetime
    expires_at: datetime
    session_version: int


def create_session_token(user_id: int, role: str, session_version: int = 0) -> str:
    """JWT with `sub` (user id), `role`, `sv`, `iat`, `exp` (now + JWT_EXPIRE_MINUTES)."""
    settings = get_settings()
    now = utc_now().replace(tzinfo=UTC)
    payload = {
        "sub": str(user_id),
        "role": role,
        "sv": session_version,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret.get_secret_value(), algorithm=JWT_ALGORITHM)


def decode_session_token(token: str) -> SessionClaims | None:
    """Claims of a valid, unexpired token; None for anything else (bad signature, expired …).

    Expiry is checked against `utc_now()` (not PyJWT's own clock) so tests can freeze time.
    """
    try:
        payload = jwt.decode(
            token,
            get_settings().jwt_secret.get_secret_value(),
            algorithms=[JWT_ALGORITHM],
            options={
                "require": ["sub", "role", "iat", "exp"],
                "verify_exp": False,
                "verify_iat": False,
                "verify_nbf": False,
            },
        )
        claims = SessionClaims(
            user_id=int(payload["sub"]),
            role=str(payload["role"]),
            issued_at=datetime.fromtimestamp(int(payload["iat"]), UTC).replace(tzinfo=None),
            expires_at=datetime.fromtimestamp(int(payload["exp"]), UTC).replace(tzinfo=None),
            session_version=int(payload.get("sv", 0)),
        )
    except (jwt.InvalidTokenError, ValueError, TypeError, OverflowError):
        return None
    if utc_now() >= claims.expires_at:
        return None
    return claims


# --- Cookie -----------------------------------------------------------------------------------


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=get_settings().jwt_expire_minutes * 60,
        path=COOKIE_PATH,
        secure=True,
        httponly=True,
        samesite="strict",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(
        SESSION_COOKIE, path=COOKIE_PATH, secure=True, httponly=True, samesite="strict"
    )


def _session_cookie_headers(token: str) -> list[tuple[bytes, bytes]]:
    carrier = Response()
    set_session_cookie(carrier, token)
    return [(name, value) for name, value in carrier.raw_headers if name == b"set-cookie"]


class SessionRefreshMiddleware:
    """Adds the refreshed session cookie to every response of an authenticated request.

    Done as middleware (not via the endpoint's Response) so the refresh also reaches error
    responses (e.g. 409) and endpoints that return a Response directly (downloads, 204).
    A response that already sets `stets_session` itself (login, logout) is left unchanged.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        state = scope.setdefault("state", {})

        async def send_with_cookie(message: Message) -> None:
            token = state.get(_REFRESH_STATE_KEY)
            if message["type"] == "http.response.start" and token:
                headers = MutableHeaders(scope=message)
                already_set = any(
                    value.startswith(f"{SESSION_COOKIE}=")
                    for value in headers.getlist("set-cookie")
                )
                if not already_set:
                    for name, value in _session_cookie_headers(token):
                        headers.append(name.decode("latin-1"), value.decode("latin-1"))
            await send(message)

        await self.app(scope, receive, send_with_cookie)


# --- current_user -----------------------------------------------------------------------------


def current_user(request: Request, session: Session = Depends(get_db)) -> User:
    """The logged-in user, reloaded from the database on every request.

    401 UNAUTHENTICATED when the cookie is missing, invalid or expired, when the user no longer
    exists, when the user has been made passive (BR-16: access ends on the next request), or when a
    member has logged in again elsewhere (P3-K1).
    On success the session cookie is refreshed (sliding 30-minute expiry, NFR-05).
    """
    token = request.cookies.get(SESSION_COOKIE)
    claims = decode_session_token(token) if token else None
    if claims is None:
        raise UnauthenticatedError()
    user = session.get(User, claims.user_id)
    if user is None or not user.is_active:
        raise UnauthenticatedError()
    if user.role.role_name == RoleName.UYE and claims.session_version != user.session_version:
        raise UnauthenticatedError()
    request.scope.setdefault("state", {})[_REFRESH_STATE_KEY] = create_session_token(
        user.user_id, user.role.role_name, user.session_version
    )
    return user


def polling_user(request: Request, user: User = Depends(current_user)) -> User:
    """`current_user` for requests a page repeats by itself: they do not extend the session.

    Otherwise an open page would keep an idle user logged in forever (NFR-05).
    """
    do_not_extend_session(request)
    return user


def do_not_extend_session(request: Request) -> None:
    """For an endpoint that a page repeats by itself and that has its own role check."""
    request.scope["state"].pop(_REFRESH_STATE_KEY, None)
