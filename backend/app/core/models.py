"""Core tables used by the shared core services: roles, users, alerts, audit_logs.

They live in `core` (not in a module) because core services — `current_user`, `require_roles`,
`alerts.raise_alert/resolve_alerts`, `audit.log` — must use them, and `core` never imports modules.
Owner: Kusai. Columns follow the shared database schema; do not change them without approval.
"""

import enum
from datetime import datetime
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import MYSQL_TABLE_OPTIONS, Base, IdType, enum_type, restrict_fk
from app.core.privacy import NOTICE_VERSION


class RoleName(enum.StrEnum):
    YONETICI = "YONETICI"
    DEPO_SORUMLUSU = "DEPO_SORUMLUSU"
    TEKNIK_PERSONEL = "TEKNIK_PERSONEL"
    UYE = "UYE"  # Proje 3 (P3-F0): member account, sees only its own data


class AlertType(enum.StrEnum):
    DUSUK_STOK = "DUSUK_STOK"
    BAKIM_YAKLASIYOR = "BAKIM_YAKLASIYOR"
    BAKIM_GECIKTI = "BAKIM_GECIKTI"
    IADE_GECIKTI = "IADE_GECIKTI"


class AlertStatus(enum.StrEnum):
    ACIK = "ACIK"
    OKUNDU = "OKUNDU"
    COZULDU = "COZULDU"


class Role(Base):
    __tablename__ = "roles"
    __table_args__ = (MYSQL_TABLE_OPTIONS,)

    role_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    # Values are RoleName codes; kept as varchar(50) exactly as in the schema.
    role_name: Mapped[str] = mapped_column(sa.String(50), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(sa.String(255))


class User(Base):
    __tablename__ = "users"
    __table_args__ = (MYSQL_TABLE_OPTIONS,)

    user_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    role_id: Mapped[int] = mapped_column(IdType, restrict_fk("roles.role_id"), nullable=False)
    full_name: Mapped[str] = mapped_column(sa.String(120), nullable=False)
    # Stored lower-case by the service layer.
    email: Mapped[str] = mapped_column(sa.String(190), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(sa.String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default=sa.text("1"))
    failed_attempts: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=sa.text("0")
    )
    locked_until: Mapped[datetime | None] = mapped_column(sa.DateTime)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime, nullable=False, server_default=sa.func.current_timestamp()
    )
    # P3-F0. Nullable in the database (no placeholder for old rows); the API requires it.
    phone: Mapped[str | None] = mapped_column(sa.String(30))
    # P3-F0: a member account is linked to one person record (zimmet goes to that person).
    person_id: Mapped[int | None] = mapped_column(
        IdType, restrict_fk("persons.person_id"), unique=True
    )
    # P3-F0: raised on every member login so only the newest session stays valid (P3-K1).
    session_version: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=sa.text("0")
    )
    # KVKK (#178): which version of the Aydınlatma Metni the member read, and when.
    privacy_notice_version: Mapped[str | None] = mapped_column(sa.String(20))
    privacy_notice_at: Mapped[datetime | None] = mapped_column(sa.DateTime)
    # KVKK (#178): set when an approved erasure request made this account anonymous, for good.
    anonymized_at: Mapped[datetime | None] = mapped_column(sa.DateTime)

    # ORM-only (no schema change): the role is loaded together with the user.
    role: Mapped[Role] = relationship(lazy="joined", innerjoin=True)

    @property
    def privacy_notice_required(self) -> bool:
        """A member must read and confirm the current Aydınlatma Metni (#178)."""
        return self.role.role_name == RoleName.UYE and self.privacy_notice_version != NOTICE_VERSION


class Alert(Base):
    __tablename__ = "alerts"
    __table_args__ = (
        sa.Index("ix_alerts_status_alert_type", "status", "alert_type"),
        MYSQL_TABLE_OPTIONS,
    )

    alert_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    alert_type: Mapped[AlertType] = mapped_column(enum_type(AlertType), nullable=False)
    equipment_id: Mapped[int | None] = mapped_column(IdType, restrict_fk("equipment.equipment_id"))
    facility_id: Mapped[int | None] = mapped_column(IdType, restrict_fk("facilities.facility_id"))
    assignment_id: Mapped[int | None] = mapped_column(
        IdType, restrict_fk("assignments.assignment_id")
    )
    plan_id: Mapped[int | None] = mapped_column(IdType, restrict_fk("maintenance_plans.plan_id"))
    message: Mapped[str] = mapped_column(sa.String(500), nullable=False)
    status: Mapped[AlertStatus] = mapped_column(
        enum_type(AlertStatus), nullable=False, server_default=AlertStatus.ACIK.value
    )
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime, nullable=False, server_default=sa.func.current_timestamp()
    )


class AuditLog(Base):
    """Insert-only audit trail (FR-42)."""

    __tablename__ = "audit_logs"
    __table_args__ = (
        sa.Index("ix_audit_logs_created_at", "created_at"),
        sa.Index("ix_audit_logs_entity_id_entity_type", "entity_id", "entity_type"),
        MYSQL_TABLE_OPTIONS,
    )

    audit_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    # Nullable: failed logins with an unknown e-mail have no user.
    user_id: Mapped[int | None] = mapped_column(IdType, restrict_fk("users.user_id"))
    action: Mapped[str] = mapped_column(sa.String(60), nullable=False)
    entity_type: Mapped[str] = mapped_column(sa.String(60), nullable=False)
    entity_id: Mapped[int | None] = mapped_column(IdType)
    details: Mapped[dict[str, Any] | None] = mapped_column(sa.JSON)
    ip_address: Mapped[str | None] = mapped_column(sa.String(45))
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime, nullable=False, server_default=sa.func.current_timestamp()
    )
