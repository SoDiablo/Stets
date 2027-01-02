"""KVKK tables: the facility's contact data and the members' erasure requests (#178).

Owner: Kusai. The tables are created in migration 0006, before the screens that use them (the next
pull request), so every installation on 0006 has the same schema.
"""

import enum
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import MYSQL_TABLE_OPTIONS, Base, IdType, enum_type, restrict_fk


class ErasureStatus(enum.StrEnum):
    BEKLIYOR = "BEKLIYOR"
    ONAYLANDI = "ONAYLANDI"
    REDDEDILDI = "REDDEDILDI"


class PrivacySettings(Base):
    """Who is responsible for the data (shown in the texts). One row; none = the defaults."""

    __tablename__ = "privacy_settings"
    __table_args__ = (
        sa.CheckConstraint("settings_id = 1", name="single_row"),
        MYSQL_TABLE_OPTIONS,
    )

    settings_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=False)
    controller_name: Mapped[str] = mapped_column(sa.String(150), nullable=False)
    controller_address: Mapped[str] = mapped_column(sa.String(300), nullable=False)
    controller_email: Mapped[str] = mapped_column(sa.String(190), nullable=False)
    updated_by: Mapped[int] = mapped_column(IdType, restrict_fk("users.user_id"), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(sa.DateTime, nullable=False)


class ErasureRequest(Base):
    """A member asks to be erased; the Yönetici approves (anonymizes) or rejects."""

    __tablename__ = "privacy_erasure_requests"
    __table_args__ = (
        sa.CheckConstraint(
            "(status = 'BEKLIYOR') = (decided_at IS NULL)", name="decided_when_not_waiting"
        ),
        MYSQL_TABLE_OPTIONS,
    )

    request_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    member_user_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("users.user_id"), nullable=False
    )
    reason: Mapped[str | None] = mapped_column(sa.String(500))
    status: Mapped[ErasureStatus] = mapped_column(
        enum_type(ErasureStatus), nullable=False, server_default=ErasureStatus.BEKLIYOR.value
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime, nullable=False, server_default=sa.func.current_timestamp()
    )
    decided_by: Mapped[int | None] = mapped_column(IdType, restrict_fk("users.user_id"))
    decided_at: Mapped[datetime | None] = mapped_column(sa.DateTime)
    decision_reason: Mapped[str | None] = mapped_column(sa.String(500))
