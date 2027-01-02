"""Notifications — database access. Owner: Kusai (P3-K3). Only this module's service imports it."""

from collections.abc import Collection, Iterable

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.alerts import OPEN_STATUSES
from app.core.models import Alert, AlertStatus, AlertType
from app.core.time import utc_now
from app.modules.notifications.models import Notification


def add(session: Session, notification: Notification) -> None:
    session.add(notification)
    session.flush()


def newest_for_user(session: Session, user_id: int, limit: int | None) -> list[Notification]:
    statement = (
        select(Notification)
        .where(Notification.user_id == user_id)
        .order_by(Notification.created_at.desc(), Notification.notification_id.desc())
        .limit(limit)
    )
    return list(session.scalars(statement))


def replace_in_messages(
    session: Session, entity_type: str, entity_ids: Collection[int], old: str, new: str
) -> None:
    session.execute(
        update(Notification)
        .where(Notification.entity_type == entity_type, Notification.entity_id.in_(entity_ids))
        .values(message=func.replace(Notification.message, old, new))
        .execution_options(synchronize_session="fetch")
    )


def newest_alerts(session: Session, types: Iterable[AlertType], limit: int) -> list[Alert]:
    statement = (
        select(Alert)
        .where(Alert.alert_type.in_(types), Alert.status.in_(OPEN_STATUSES))
        .order_by(Alert.created_at.desc(), Alert.alert_id.desc())
        .limit(limit)
    )
    return list(session.scalars(statement))


def count_unread(session: Session, user_id: int, types: Iterable[AlertType]) -> int:
    own = select(func.count()).where(
        Notification.user_id == user_id, Notification.is_read.is_(False)
    )
    alerts = select(func.count()).where(
        Alert.alert_type.in_(types), Alert.status == AlertStatus.ACIK
    )
    return session.scalar(own) + session.scalar(alerts)


def get_for_user(session: Session, notification_id: int, user_id: int) -> Notification | None:
    return session.scalar(
        select(Notification).where(
            Notification.notification_id == notification_id, Notification.user_id == user_id
        )
    )


def get_alert(session: Session, alert_id: int, types: Iterable[AlertType]) -> Alert | None:
    return session.scalar(
        select(Alert).where(Alert.alert_id == alert_id, Alert.alert_type.in_(types))
    )


def mark_read(session: Session, user_id: int, notification_id: int | None = None) -> None:
    """One notification of the user, or all of them."""
    statement = update(Notification).where(
        Notification.user_id == user_id, Notification.is_read.is_(False)
    )
    if notification_id is not None:
        statement = statement.where(Notification.notification_id == notification_id)
    session.execute(statement.values(is_read=True, read_at=utc_now()))


def mark_alerts_read(
    session: Session, types: Iterable[AlertType], alert_id: int | None = None
) -> None:
    """ACIK → OKUNDU only, so an alert that was resolved meanwhile stays COZULDU."""
    statement = update(Alert).where(Alert.alert_type.in_(types), Alert.status == AlertStatus.ACIK)
    if alert_id is not None:
        statement = statement.where(Alert.alert_id == alert_id)
    session.execute(statement.values(status=AlertStatus.OKUNDU))
