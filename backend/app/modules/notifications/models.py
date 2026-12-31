"""Per-user in-app notifications (P3-F0, filled by P3-K3). Owner: Kusai.

Next to the role-based `alerts` table, which stays unchanged. No SMS, no e-mail.
"""

from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import MYSQL_TABLE_OPTIONS, Base, IdType, restrict_fk


class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        sa.Index("ix_notifications_user_id_is_read", "user_id", "is_read"),
        MYSQL_TABLE_OPTIONS,
    )

    notification_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(IdType, restrict_fk("users.user_id"), nullable=False)
    title: Mapped[str] = mapped_column(sa.String(150), nullable=False)
    message: Mapped[str] = mapped_column(sa.String(500), nullable=False)
    # The record the bell opens (reservation, subscription, fault, assignment), as in audit_logs.
    entity_type: Mapped[str | None] = mapped_column(sa.String(60))
    entity_id: Mapped[int | None] = mapped_column(IdType)
    is_read: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default=sa.text("0"))
    read_at: Mapped[datetime | None] = mapped_column(sa.DateTime)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime, nullable=False, server_default=sa.func.current_timestamp()
    )
