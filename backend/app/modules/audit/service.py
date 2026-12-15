from datetime import datetime
from typing import Any

from sqlalchemy import Select, and_, select
from sqlalchemy.orm import Session

from app.core.models import AuditLog, Role, User
from app.core.pagination import Page, PageParams, paginate

USER_ENTITY = "user"


def list_audit_logs(
    session: Session,
    params: PageParams,
    *,
    user_id: int | None = None,
    action: str | None = None,
    entity_type: str | None = None,
    entity_id: int | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
) -> Page[Any]:
    statement: Select[Any] = (
        select(AuditLog, User.full_name, Role.role_name)
        .outerjoin(User, User.user_id == AuditLog.user_id)
        .outerjoin(Role, Role.role_id == User.role_id)
    )
    conditions = []
    if user_id is not None:
        conditions.append(AuditLog.user_id == user_id)
    if action:
        conditions.append(AuditLog.action == action)
    if entity_type:
        conditions.append(AuditLog.entity_type == entity_type)
    if entity_id is not None:
        conditions.append(AuditLog.entity_id == entity_id)
    if date_from is not None:
        conditions.append(AuditLog.created_at >= date_from)
    if date_to is not None:
        conditions.append(AuditLog.created_at <= date_to)
    if conditions:
        statement = statement.where(and_(*conditions))
    statement = statement.order_by(AuditLog.created_at.desc(), AuditLog.audit_id.desc())
    rows = paginate(session, statement, params)
    user_names = _user_names(session, [log for log, _name, _role in rows.items])
    rows.items = [
        {
            **log.__dict__,
            "user_name": user_name,
            "user_role": role_name.value if hasattr(role_name, "value") else role_name,
            "entity_label": user_names.get(log.entity_id)
            if log.entity_type == USER_ENTITY and log.entity_id is not None
            else None,
        }
        for log, user_name, role_name in rows.items
    ]
    return rows


def _user_names(session: Session, logs: list[AuditLog]) -> dict[int, str]:
    """Names of the users the page's rows are about (UI-2: "Ayşe Yılmaz", not "user #1").

    Only users: `audit` may read nothing but `core` (integration map); the screen looks up the
    names of other records through their own list endpoints.
    """
    ids = {
        log.entity_id
        for log in logs
        if log.entity_type == USER_ENTITY and log.entity_id is not None
    }
    if not ids:
        return {}
    statement = select(User.user_id, User.full_name).where(User.user_id.in_(ids))
    return {user_id: name for user_id, name in session.execute(statement)}
