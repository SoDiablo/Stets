"""Login, lock-out, logout and password change (FR-01, FR-02, FR-05, BR-16, FR-42). Owner: Kusai.

Order of checks in `login` (system-architecture §4.4):
1. unknown e-mail           → 401 INVALID_CREDENTIALS (same message as a wrong password)
2. lock still running       → 423 ACCOUNT_LOCKED, even with the correct password (FR-02)
3. wrong password           → failed_attempts + 1; at AUTH_MAX_FAILED_ATTEMPTS (3) the account is
                              locked for AUTH_LOCK_MINUTES (15) → 423, otherwise 401
4. passive user             → 403 ACCOUNT_INACTIVE (BR-16) — only after a correct password, so
                              the answer does not reveal the account status to a guesser
5. success                  → counter and lock cleared, LOGIN_SUCCESS audited; a member's earlier
                              session ends (one active session per member, P3-K1)

Every outcome is audited and committed before the error is raised.
"""

import logging
import math
from datetime import datetime, timedelta

from sqlalchemy.orm import Session

from app.core import audit
from app.core.audit import AuditAction
from app.core.config import get_settings
from app.core.errors import (
    AccountInactiveError,
    AccountLockedError,
    ConflictError,
    InvalidCredentialsError,
    ValidationFailedError,
)
from app.core.models import RoleName, User
from app.core.security import (
    dummy_password_hash,
    hash_password,
    normalize_email,
    verify_password,
)
from app.core.time import to_iso_utc, utc_now
from app.modules.auth.repository import get_user_by_email_for_update

logger = logging.getLogger(__name__)

ENTITY = "user"
WRONG_CURRENT_MESSAGE = "Mevcut parola hatalı."
SAME_AS_OLD_MESSAGE = "Yeni parola eskisiyle aynı olamaz."


def _locked_error(locked_until: datetime, now: datetime) -> AccountLockedError:
    minutes = max(1, math.ceil((locked_until - now).total_seconds() / 60))
    attempts = get_settings().auth_max_failed_attempts
    return AccountLockedError(
        f"Hesabınız geçici olarak kilitlendi. {attempts} hatalı deneme yapıldı. "
        f"{minutes} dakika sonra tekrar deneyin.",
        details={"locked_until": to_iso_utc(locked_until), "remaining_minutes": minutes},
    )


def login(session: Session, email: str, password: str) -> User:
    """Check the credentials and return the user; raises the contract errors otherwise."""
    settings = get_settings()
    now = utc_now()
    user = get_user_by_email_for_update(session, email)

    if user is None:
        verify_password(password, dummy_password_hash())  # same response time as a real check
        audit.log(
            session,
            None,
            AuditAction.LOGIN_FAILED,
            ENTITY,
            None,
            {"email": normalize_email(email)[:190], "reason": "UNKNOWN_EMAIL"},
        )
        session.commit()
        raise InvalidCredentialsError()

    if user.locked_until is not None:
        if user.locked_until > now:
            audit.log(
                session,
                user.user_id,
                AuditAction.LOGIN_FAILED,
                ENTITY,
                user.user_id,
                {"reason": "ACCOUNT_LOCKED"},
            )
            session.commit()
            raise _locked_error(user.locked_until, now)
        # The lock has run out: the user starts again with a fresh counter.
        user.locked_until = None
        user.failed_attempts = 0

    if not verify_password(password, user.password_hash):
        user.failed_attempts += 1
        audit.log(
            session,
            user.user_id,
            AuditAction.LOGIN_FAILED,
            ENTITY,
            user.user_id,
            {"reason": "WRONG_PASSWORD", "failed_attempts": user.failed_attempts},
        )
        if user.failed_attempts >= settings.auth_max_failed_attempts:
            user.locked_until = now + timedelta(minutes=settings.auth_lock_minutes)
            audit.log(
                session,
                user.user_id,
                AuditAction.ACCOUNT_LOCKED,
                ENTITY,
                user.user_id,
                {"locked_until": to_iso_utc(user.locked_until)},
            )
            session.commit()
            logger.warning("Account locked after failed logins: user_id=%s", user.user_id)
            raise _locked_error(user.locked_until, now)
        session.commit()
        raise InvalidCredentialsError()

    if not user.is_active:
        audit.log(
            session,
            user.user_id,
            AuditAction.LOGIN_FAILED,
            ENTITY,
            user.user_id,
            {"reason": "ACCOUNT_INACTIVE"},
        )
        session.commit()
        raise AccountInactiveError()

    user.failed_attempts = 0
    user.locked_until = None
    if user.role.role_name == RoleName.UYE:
        user.session_version += 1
    audit.log(session, user.user_id, AuditAction.LOGIN_SUCCESS, ENTITY, user.user_id)
    session.commit()
    logger.info("Login: user_id=%s", user.user_id)
    return user


def change_password(session: Session, user: User, current_password: str, new_password: str) -> None:
    """FR-05 (first half): the user sets a new password; the current session stays valid.

    The new password's format is checked by the schema (≥ 8 characters, a letter and a digit).
    Neither password is logged, audited or returned.
    """
    if not verify_password(current_password, user.password_hash):
        raise ValidationFailedError(
            {"current_password": WRONG_CURRENT_MESSAGE}, message=WRONG_CURRENT_MESSAGE
        )
    if new_password == current_password:
        raise ConflictError(SAME_AS_OLD_MESSAGE)

    user.password_hash = hash_password(new_password)
    audit.log(session, user.user_id, AuditAction.PASSWORD_CHANGED, ENTITY, user.user_id)
    session.commit()
    logger.info("Password changed: user_id=%s", user.user_id)


def logout(session: Session, user: User) -> None:
    audit.log(session, user.user_id, AuditAction.LOGOUT, ENTITY, user.user_id)
    session.commit()
    logger.info("Logout: user_id=%s", user.user_id)
