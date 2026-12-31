"""Notifications — response schemas (P3-K3). Owner: Kusai."""

from typing import Literal

from pydantic import BaseModel

from app.core.models import AlertType
from app.core.time import UtcDateTime


class NotificationItem(BaseModel):
    """One line of the bell: a per-user notification or a role-based alert."""

    source: Literal["notification", "alert"]
    id: int
    alert_type: AlertType | None = None
    title: str | None = None
    message: str
    entity_type: str | None = None
    entity_id: int | None = None
    is_read: bool
    created_at: UtcDateTime


class NotificationList(BaseModel):
    items: list[NotificationItem]
    unread_count: int
