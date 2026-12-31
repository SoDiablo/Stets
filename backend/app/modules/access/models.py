"""QR entry/exit tables: access_points, access_passes, access_logs (P3-F0, filled by P3-K4/H4).

Owner: Kusai. The member's rotating QR (QR Oluştur) is signed and short-lived and needs no table.
"""

import enum
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import MYSQL_TABLE_OPTIONS, Base, IdType, enum_type, restrict_fk


class AccessDirection(enum.StrEnum):
    GIRIS = "GIRIS"
    CIKIS = "CIKIS"


class AccessMethod(enum.StrEnum):
    QR_OKUT = "QR_OKUT"  # member scans the gate's printed code
    QR_OLUSTUR = "QR_OLUSTUR"  # member shows the rotating QR to the gate reader
    ERISIM_QR = "ERISIM_QR"  # staff-issued access QR (member without a phone)


class AccessResult(enum.StrEnum):
    KABUL = "KABUL"
    RED = "RED"


class AccessPoint(Base):
    """A printed gate code. Re-creating it makes the old one passive (only the newest is valid)."""

    __tablename__ = "access_points"
    __table_args__ = (
        sa.Index("ix_access_points_facility_id_direction", "facility_id", "direction"),
        MYSQL_TABLE_OPTIONS,
    )

    point_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    facility_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("facilities.facility_id"), nullable=False
    )
    direction: Mapped[AccessDirection] = mapped_column(enum_type(AccessDirection), nullable=False)
    # Random value printed in the QR; not a secret of a person, so it is stored as is.
    code: Mapped[str] = mapped_column(sa.String(64), unique=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default=sa.text("1"))
    created_by: Mapped[int] = mapped_column(IdType, restrict_fk("users.user_id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime, nullable=False, server_default=sa.func.current_timestamp()
    )


class AccessPass(Base):
    """Staff-issued access QR for one member: limited time window and number of uses."""

    __tablename__ = "access_passes"
    __table_args__ = (
        sa.CheckConstraint("valid_until > valid_from", name="range_order"),
        sa.CheckConstraint("max_uses > 0", name="max_uses_positive"),
        sa.CheckConstraint("used_count BETWEEN 0 AND max_uses", name="used_count_range"),
        MYSQL_TABLE_OPTIONS,
    )

    pass_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    member_user_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("users.user_id"), nullable=False
    )
    reservation_id: Mapped[int | None] = mapped_column(
        IdType, restrict_fk("reservations.reservation_id")
    )
    code: Mapped[str] = mapped_column(sa.String(64), unique=True, nullable=False)
    valid_from: Mapped[datetime] = mapped_column(sa.DateTime, nullable=False)
    valid_until: Mapped[datetime] = mapped_column(sa.DateTime, nullable=False)
    max_uses: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    used_count: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default=sa.text("0"))
    is_active: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default=sa.text("1"))
    created_by: Mapped[int] = mapped_column(IdType, restrict_fk("users.user_id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime, nullable=False, server_default=sa.func.current_timestamp()
    )


class AccessLog(Base):
    """Insert-only entry/exit attempts, accepted and refused. "Inside" = last accepted is GIRIS."""

    __tablename__ = "access_logs"
    __table_args__ = (
        sa.Index("ix_access_logs_member_user_id_created_at", "member_user_id", "created_at"),
        sa.Index("ix_access_logs_facility_id_created_at", "facility_id", "created_at"),
        MYSQL_TABLE_OPTIONS,
    )

    log_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    member_user_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("users.user_id"), nullable=False
    )
    facility_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("facilities.facility_id"), nullable=False
    )
    point_id: Mapped[int | None] = mapped_column(IdType, restrict_fk("access_points.point_id"))
    pass_id: Mapped[int | None] = mapped_column(IdType, restrict_fk("access_passes.pass_id"))
    reservation_id: Mapped[int | None] = mapped_column(
        IdType, restrict_fk("reservations.reservation_id")
    )
    subscription_id: Mapped[int | None] = mapped_column(
        IdType, restrict_fk("subscriptions.subscription_id")
    )
    # The staff account running the "Kapı Okuyucu" page, when the gate read the QR.
    reader_user_id: Mapped[int | None] = mapped_column(IdType, restrict_fk("users.user_id"))
    direction: Mapped[AccessDirection] = mapped_column(enum_type(AccessDirection), nullable=False)
    method: Mapped[AccessMethod] = mapped_column(enum_type(AccessMethod), nullable=False)
    result: Mapped[AccessResult] = mapped_column(enum_type(AccessResult), nullable=False)
    refusal_reason: Mapped[str | None] = mapped_column(sa.String(200))
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime, nullable=False, server_default=sa.func.current_timestamp()
    )
