"""Notifications — service layer. Owner: Kusai (P3-K3). Other modules import only this file.

The bell shows two things in one list:
- per-user notifications (`notify_user`), which only their owner can read, and
- the role-based alerts of `app.core.alerts`. Their read status is shared by everyone who sees
  the alert, because `alerts.status` is one value per alert (approved decision, ACIK → OKUNDU).
"""

from collections.abc import Collection

from sqlalchemy.orm import Session

from app.core.alerts import IDENTIFYING_TARGET, VISIBLE_ALERT_TYPES
from app.core.errors import NotFoundError
from app.core.models import Alert, AlertStatus, AlertType, RoleName, User
from app.core.time import utc_now
from app.modules.notifications import repository
from app.modules.notifications.models import Notification
from app.modules.notifications.schemas import NotificationItem, NotificationList

LIST_LIMIT = 50
TITLE_MAX_LENGTH = 150
MESSAGE_MAX_LENGTH = 500

ALERT_ENTITY = {
    "equipment_id": "equipment",
    "assignment_id": "assignment",
    "plan_id": "maintenance_plan",
}


def notify_user(
    session: Session,
    user_id: int,
    title: str,
    message: str,
    *,
    entity_type: str | None = None,
    entity_id: int | None = None,
) -> None:
    """Add an in-app notification for one user inside the caller's transaction (no commit).

    `entity_type` names the record a click opens, as in the audit log: "reservation",
    "subscription", "fault_report" or "assignment". ValueError for an empty or too long text.
    """
    title, message = title.strip(), message.strip()
    if not title or len(title) > TITLE_MAX_LENGTH:
        raise ValueError(f"title must contain 1–{TITLE_MAX_LENGTH} characters")
    if not message or len(message) > MESSAGE_MAX_LENGTH:
        raise ValueError(f"message must contain 1–{MESSAGE_MAX_LENGTH} characters")
    if (entity_type is None) != (entity_id is None):
        raise ValueError("entity_type and entity_id belong together")
    repository.add(
        session,
        Notification(
            user_id=user_id,
            title=title,
            message=message,
            entity_type=entity_type,
            entity_id=entity_id,
            created_at=utc_now(),
        ),
    )


def list_for_export(session: Session, user_id: int) -> list[Notification]:
    """#178: every notification of one member, for the download of his own data."""
    return repository.newest_for_user(session, user_id, None)


def replace_name(session: Session, reservation_ids: Collection[int], old: str, new: str) -> None:
    """#178: the notifications to staff about these reservations name the member. No commit."""
    repository.replace_in_messages(session, "reservation", reservation_ids, old, new)


def _alert_types(user: User) -> frozenset[AlertType]:
    return VISIBLE_ALERT_TYPES[RoleName(user.role.role_name)]


def _from_alert(alert: Alert) -> NotificationItem:
    target = IDENTIFYING_TARGET[alert.alert_type]
    return NotificationItem(
        source="alert",
        id=alert.alert_id,
        alert_type=alert.alert_type,
        message=alert.message,
        entity_type=ALERT_ENTITY[target],
        entity_id=getattr(alert, target),
        is_read=alert.status != AlertStatus.ACIK,
        created_at=alert.created_at,
    )


def _from_notification(row: Notification) -> NotificationItem:
    return NotificationItem(
        source="notification",
        id=row.notification_id,
        title=row.title,
        message=row.message,
        entity_type=row.entity_type,
        entity_id=row.entity_id,
        is_read=row.is_read,
        created_at=row.created_at,
    )


def list_notifications(session: Session, user: User) -> NotificationList:
    """The newest LIST_LIMIT entries; `unread_count` also counts the older ones."""
    types = _alert_types(user)
    items = [
        *map(_from_notification, repository.newest_for_user(session, user.user_id, LIST_LIMIT)),
        *map(_from_alert, repository.newest_alerts(session, types, LIST_LIMIT)),
    ]
    items.sort(key=lambda item: item.created_at, reverse=True)
    return NotificationList(
        items=items[:LIST_LIMIT],
        unread_count=repository.count_unread(session, user.user_id, types),
    )


def mark_read(session: Session, user: User, notification_id: int) -> None:
    """404 for another user's notification: its existence is not revealed."""
    if repository.get_for_user(session, notification_id, user.user_id) is None:
        raise NotFoundError("Bildirim bulunamadı.")
    repository.mark_read(session, user.user_id, notification_id)
    session.commit()


def mark_alert_read(session: Session, user: User, alert_id: int) -> None:
    """404 for an alert type the role does not see."""
    types = _alert_types(user)
    if repository.get_alert(session, alert_id, types) is None:
        raise NotFoundError("Bildirim bulunamadı.")
    repository.mark_alerts_read(session, types, alert_id)
    session.commit()


def mark_all_read(session: Session, user: User) -> None:
    repository.mark_read(session, user.user_id)
    repository.mark_alerts_read(session, _alert_types(user))
    session.commit()
