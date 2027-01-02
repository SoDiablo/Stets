"""Audit log (FR-42): one insert-only `audit_logs` row per critical action.

    audit.log(session, user.user_id, AuditAction.STOCK_MOVEMENT_CREATED, "stock_movement",
              movement.movement_id, {"quantity": 5})

Called inside the caller's transaction (never commits). The client IP address is taken from the
current request automatically (see `ClientIpMiddleware`).
"""

import enum
from contextvars import ContextVar
from typing import Any

from pydantic_core import to_jsonable_python
from sqlalchemy.orm import Session
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.models import AuditLog
from app.core.time import utc_now


class AuditAction(enum.StrEnum):
    """Mandatory audit actions. New actions are added here through a reviewed PR."""

    # Kusai — authentication and users
    LOGIN_SUCCESS = "LOGIN_SUCCESS"
    LOGIN_FAILED = "LOGIN_FAILED"
    ACCOUNT_LOCKED = "ACCOUNT_LOCKED"
    LOGOUT = "LOGOUT"
    PASSWORD_CHANGED = "PASSWORD_CHANGED"  # noqa: S105  (action name, not a password)
    PASSWORD_RESET = "PASSWORD_RESET"  # noqa: S105  (action name, not a password)
    USER_CREATED = "USER_CREATED"
    USER_UPDATED = "USER_UPDATED"
    USER_ROLE_CHANGED = "USER_ROLE_CHANGED"
    USER_STATUS_CHANGED = "USER_STATUS_CHANGED"
    # Lina — inventory
    EQUIPMENT_CREATED = "EQUIPMENT_CREATED"
    EQUIPMENT_UPDATED = "EQUIPMENT_UPDATED"
    EQUIPMENT_STATUS_CHANGED = "EQUIPMENT_STATUS_CHANGED"
    STOCK_MOVEMENT_CREATED = "STOCK_MOVEMENT_CREATED"
    # Hussam — assignments
    PERSON_CREATED = "PERSON_CREATED"
    PERSON_UPDATED = "PERSON_UPDATED"
    ASSIGNMENT_CREATED = "ASSIGNMENT_CREATED"
    ASSIGNMENT_RETURNED = "ASSIGNMENT_RETURNED"
    ASSIGNMENT_LOST = "ASSIGNMENT_LOST"
    ASSIGNMENT_EXCEPTION_GRANTED = "ASSIGNMENT_EXCEPTION_GRANTED"
    # Hussam — reservations
    RESERVATION_CREATED = "RESERVATION_CREATED"
    RESERVATION_CANCELLED = "RESERVATION_CANCELLED"
    RESERVATION_POSTPONED = "RESERVATION_POSTPONED"
    EQUIPMENT_REQUEST_ASSIGNED = "EQUIPMENT_REQUEST_ASSIGNED"
    EQUIPMENT_REQUEST_REJECTED = "EQUIPMENT_REQUEST_REJECTED"
    EQUIPMENT_LIMIT_CHANGED = "EQUIPMENT_LIMIT_CHANGED"
    # Hilana — facilities, maintenance, faults
    FACILITY_CREATED = "FACILITY_CREATED"
    FACILITY_UPDATED = "FACILITY_UPDATED"
    FACILITY_STATUS_CHANGED = "FACILITY_STATUS_CHANGED"
    MAINTENANCE_PLAN_CREATED = "MAINTENANCE_PLAN_CREATED"
    MAINTENANCE_RECORDED = "MAINTENANCE_RECORDED"
    FAULT_REPORTED = "FAULT_REPORTED"
    FAULT_STATUS_CHANGED = "FAULT_STATUS_CHANGED"
    FAULT_SCRAP_REQUESTED = "FAULT_SCRAP_REQUESTED"
    FAULT_SCRAPPED = "FAULT_SCRAPPED"
    # Kusai — QR entry/exit (every attempt is in access_logs)
    ACCESS_POINT_CREATED = "ACCESS_POINT_CREATED"
    ACCESS_PASS_CREATED = "ACCESS_PASS_CREATED"  # noqa: S105  (action name, not a password)
    ACCESS_PASS_USED = "ACCESS_PASS_USED"  # noqa: S105  (action name, not a password)
    ACCESS_ENTRY_CLOSED = "ACCESS_ENTRY_CLOSED"
    # Lina - subscriptions (P3-L1)
    SUBSCRIPTION_CREATED = "SUBSCRIPTION_CREATED"
    # Lina - subscriptions (P3-L2)
    SUBSCRIPTION_PAYMENT_MARKED = "SUBSCRIPTION_PAYMENT_MARKED"
    # Lina - subscriptions (P3-L3); written by the system (no user)
    SUBSCRIPTION_CLOSED = "SUBSCRIPTION_CLOSED"
    SUBSCRIPTION_RENEWAL_REQUESTED = "SUBSCRIPTION_RENEWAL_REQUESTED"  # by the member or staff
    # Kusai - plans, prices and payments (#175)
    SUBSCRIPTION_PLAN_CREATED = "SUBSCRIPTION_PLAN_CREATED"
    SUBSCRIPTION_PLAN_UPDATED = "SUBSCRIPTION_PLAN_UPDATED"
    SUBSCRIPTION_PRICE_CHANGED = "SUBSCRIPTION_PRICE_CHANGED"
    SUBSCRIPTION_PAYMENT_RECORDED = "SUBSCRIPTION_PAYMENT_RECORDED"
    SUBSCRIPTION_PAYMENT_CORRECTED = "SUBSCRIPTION_PAYMENT_CORRECTED"
    SUBSCRIPTION_PAYMENT_LATE = "SUBSCRIPTION_PAYMENT_LATE"  # by the system, once
    SUBSCRIPTION_NOTE_ADDED = "SUBSCRIPTION_NOTE_ADDED"


_client_ip: ContextVar[str | None] = ContextVar("audit_client_ip", default=None)


def current_client_ip() -> str | None:
    return _client_ip.get()


def log(
    session: Session,
    user_id: int | None,
    action: AuditAction | str,
    entity_type: str,
    entity_id: int | None,
    details: dict[str, Any] | None = None,
) -> AuditLog:
    """Add one audit row to the caller's transaction and flush it (no commit).

    `user_id` is None only for failed logins with an unknown e-mail. `details` may contain
    dates, enums and decimals; they are converted to JSON-compatible values.
    """
    try:
        action = AuditAction(action)
    except ValueError:
        raise ValueError(f"Unknown audit action {action!r}; add it to AuditAction first") from None
    if not entity_type:
        raise ValueError("entity_type is required")

    entry = AuditLog(
        user_id=user_id,
        action=action.value,
        entity_type=entity_type,
        entity_id=entity_id,
        details=to_jsonable_python(details) if details is not None else None,
        ip_address=current_client_ip(),
        created_at=utc_now(),
    )
    session.add(entry)
    session.flush()
    return entry


class ClientIpMiddleware:
    """Makes the client IP of the current request available to `audit.log`."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        client = scope.get("client")
        token = _client_ip.set(client[0] if client else None)
        try:
            await self.app(scope, receive, send)
        finally:
            _client_ip.reset(token)
