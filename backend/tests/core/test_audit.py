"""audit.log (FR-42; M1-KUS-03)."""

import enum
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, func, select, text
from sqlalchemy.orm import Session

from app.core import audit
from app.core.audit import AuditAction, ClientIpMiddleware, current_client_ip
from app.core.models import AuditLog
from app.core.time import frozen_time


class Condition(enum.StrEnum):
    SAGLAM = "SAGLAM"


def test_log_writes_one_row_with_all_fields(db_session: Session):
    with frozen_time(datetime(2026, 11, 3, 9, 15, tzinfo=UTC)):
        entry = audit.log(
            db_session,
            None,
            AuditAction.LOGIN_FAILED,
            "user",
            None,
            {"email": "bilinmeyen@stets.local"},
        )

    stored = db_session.get(AuditLog, entry.audit_id)
    assert stored is not None
    assert (stored.user_id, stored.action, stored.entity_type, stored.entity_id) == (
        None,
        "LOGIN_FAILED",
        "user",
        None,
    )
    assert stored.details == {"email": "bilinmeyen@stets.local"}
    assert stored.created_at == datetime(2026, 11, 3, 9, 15)
    assert db_session.scalar(select(func.count()).select_from(AuditLog)) == 1


def test_details_are_converted_to_json_values(db_session: Session):
    entry = audit.log(
        db_session,
        None,
        "ASSIGNMENT_RETURNED",
        "assignment",
        7,
        {"return_date": date(2026, 11, 20), "condition": Condition.SAGLAM, "rate": Decimal("1.5")},
    )
    db_session.expire(entry)

    assert entry.details == {"return_date": "2026-11-20", "condition": "SAGLAM", "rate": "1.5"}


def test_unknown_action_is_rejected(db_session: Session):
    with pytest.raises(ValueError, match="Unknown audit action"):
        audit.log(db_session, None, "STOCK_DELETED", "equipment", 1)


def test_entity_type_is_required(db_session: Session):
    with pytest.raises(ValueError):
        audit.log(db_session, None, AuditAction.LOGOUT, "", None)


def test_log_does_not_commit(migrated_engine: Engine):
    # A plain session with a real transaction: a commit inside audit.log would be visible.
    with Session(migrated_engine) as session:
        try:
            entry = audit.log(session, None, AuditAction.LOGOUT, "user", None)
            with migrated_engine.connect() as other:
                visible = other.execute(
                    text("SELECT COUNT(*) FROM audit_logs WHERE audit_id = :id"),
                    {"id": entry.audit_id},
                ).scalar_one()
        finally:
            session.rollback()

    assert visible == 0


def test_client_ip_comes_from_the_current_request():
    app = FastAPI()
    app.add_middleware(ClientIpMiddleware)

    @app.get("/ip")
    def ip() -> dict[str, str | None]:
        return {"ip": current_client_ip()}

    assert TestClient(app).get("/ip").json() == {"ip": "testclient"}
    assert current_client_ip() is None
