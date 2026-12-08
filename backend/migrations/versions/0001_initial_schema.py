"""Initial schema: all 17 tables of the shared database design, indexes and the three roles.

Constraint names come from the naming convention in app/core/database.py.

Revision ID: 0001
Revises:
Create Date: 2026-12-08 16:01:33.259834+00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import mysql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "categories",
        sa.Column("category_id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("category_name", sa.String(length=80), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.PrimaryKeyConstraint("category_id", name=op.f("pk_categories")),
        sa.UniqueConstraint("category_name", name=op.f("uq_categories_category_name")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_turkish_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "facilities",
        sa.Column("facility_id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("facility_type", sa.String(length=60), nullable=False),
        sa.Column("surface_type", sa.String(length=60), nullable=True),
        sa.Column("location", sa.String(length=190), nullable=True),
        sa.Column("capacity", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            sa.Enum("ACIK", "BAKIMDA", "ARIZALI", "KAPALI", name="facilitystatus"),
            server_default="ACIK",
            nullable=False,
        ),
        sa.CheckConstraint("capacity > 0", name=op.f("ck_facilities_capacity_positive")),
        sa.PrimaryKeyConstraint("facility_id", name=op.f("pk_facilities")),
        sa.UniqueConstraint("name", name=op.f("uq_facilities_name")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_turkish_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "persons",
        sa.Column("person_id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("person_type", sa.Enum("PERSONEL", "SPORCU", name="persontype"), nullable=False),
        sa.Column("team_unit", sa.String(length=120), nullable=True),
        sa.Column("phone", sa.String(length=30), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
        sa.PrimaryKeyConstraint("person_id", name=op.f("pk_persons")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_turkish_ci",
        mysql_engine="InnoDB",
    )
    roles = op.create_table(
        "roles",
        sa.Column("role_id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("role_name", sa.String(length=50), nullable=False),
        sa.Column("description", sa.String(length=255), nullable=True),
        sa.PrimaryKeyConstraint("role_id", name=op.f("pk_roles")),
        sa.UniqueConstraint("role_name", name=op.f("uq_roles_role_name")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_turkish_ci",
        mysql_engine="InnoDB",
    )
    # The three roles are reference data the application cannot run without.
    op.bulk_insert(
        roles,
        [
            {
                "role_name": "YONETICI",
                "description": "Kullanıcı yönetimi, saha tanımlama, hurda onayı, tüm raporlar",
            },
            {
                "role_name": "DEPO_SORUMLUSU",
                "description": "Ürün ve stok yönetimi, stok hareketleri, zimmet ve iade",
            },
            {
                "role_name": "TEKNIK_PERSONEL",
                "description": "Bakım planı ve kaydı, saha durumu, arıza inceleme ve onarım",
            },
        ],
    )
    op.create_table(
        "equipment",
        sa.Column("equipment_id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("category_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("track_type", sa.Enum("SAYIMLI", "SERINO", name="tracktype"), nullable=False),
        sa.Column("serial_no", sa.String(length=80), nullable=True),
        sa.Column("unit", sa.String(length=20), nullable=False),
        sa.Column("stock_qty", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("min_stock", sa.Integer(), nullable=False),
        sa.Column("faulty_qty", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "status",
            sa.Enum("AKTIF", "PASIF", "HURDA", name="equipmentstatus"),
            server_default="AKTIF",
            nullable=False,
        ),
        sa.CheckConstraint(
            "(track_type = 'SAYIMLI' AND serial_no IS NULL)"
            " OR (track_type = 'SERINO' AND serial_no IS NOT NULL AND stock_qty <= 1)",
            name=op.f("ck_equipment_track_type_serial_no"),
        ),
        sa.CheckConstraint("faulty_qty >= 0", name=op.f("ck_equipment_faulty_qty_non_negative")),
        sa.CheckConstraint("min_stock >= 0", name=op.f("ck_equipment_min_stock_non_negative")),
        sa.CheckConstraint("stock_qty >= 0", name=op.f("ck_equipment_stock_qty_non_negative")),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["categories.category_id"],
            name=op.f("fk_equipment_category_id_categories"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("equipment_id", name=op.f("pk_equipment")),
        sa.UniqueConstraint("serial_no", name=op.f("uq_equipment_serial_no")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_turkish_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_equipment_category_id", "equipment", ["category_id"], unique=False)
    op.create_index("ix_equipment_name", "equipment", ["name"], unique=False)
    op.create_index("ix_equipment_status", "equipment", ["status"], unique=False)
    op.create_table(
        "maintenance_plans",
        sa.Column("plan_id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("facility_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column(
            "maintenance_type",
            sa.Enum(
                "BICME",
                "HAVALANDIRMA",
                "GUBRELEME",
                "SULAMA",
                "CIM_EKIMI",
                "ILACLAMA",
                name="maintenancetype",
            ),
            nullable=False,
        ),
        sa.Column("period_days", sa.Integer(), nullable=False),
        sa.Column("last_date", sa.Date(), nullable=True),
        sa.Column("next_date", sa.Date(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
        sa.CheckConstraint(
            "period_days BETWEEN 1 AND 365", name=op.f("ck_maintenance_plans_period_days_range")
        ),
        sa.ForeignKeyConstraint(
            ["facility_id"],
            ["facilities.facility_id"],
            name=op.f("fk_maintenance_plans_facility_id_facilities"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("plan_id", name=op.f("pk_maintenance_plans")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_turkish_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_maintenance_plans_next_date_is_active",
        "maintenance_plans",
        ["next_date", "is_active"],
        unique=False,
    )
    op.create_table(
        "users",
        sa.Column("user_id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("role_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=190), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("1"), nullable=False),
        sa.Column("failed_attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("locked_until", sa.DateTime(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["role_id"],
            ["roles.role_id"],
            name=op.f("fk_users_role_id_roles"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_users")),
        sa.UniqueConstraint("email", name=op.f("uq_users_email")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_turkish_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "assignments",
        sa.Column("assignment_id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("equipment_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("person_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("issued_by", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("returned_qty", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("issue_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("return_date", sa.Date(), nullable=True),
        sa.Column(
            "return_condition",
            sa.Enum("SAGLAM", "HASARLI", "KAYIP", name="returncondition"),
            nullable=True,
        ),
        sa.Column(
            "status",
            sa.Enum("ACIK", "GECIKMIS", "KAPANDI", name="assignmentstatus"),
            server_default="ACIK",
            nullable=False,
        ),
        sa.CheckConstraint(
            "due_date >= issue_date", name=op.f("ck_assignments_due_not_before_issue")
        ),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_assignments_quantity_positive")),
        sa.CheckConstraint(
            "returned_qty >= 0 AND returned_qty <= quantity",
            name=op.f("ck_assignments_returned_qty_range"),
        ),
        sa.ForeignKeyConstraint(
            ["equipment_id"],
            ["equipment.equipment_id"],
            name=op.f("fk_assignments_equipment_id_equipment"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["issued_by"],
            ["users.user_id"],
            name=op.f("fk_assignments_issued_by_users"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["person_id"],
            ["persons.person_id"],
            name=op.f("fk_assignments_person_id_persons"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("assignment_id", name=op.f("pk_assignments")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_turkish_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_assignments_person_id_status", "assignments", ["person_id", "status"], unique=False
    )
    op.create_index(
        "ix_assignments_status_due_date", "assignments", ["status", "due_date"], unique=False
    )
    op.create_table(
        "audit_logs",
        sa.Column("audit_id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("user_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("action", sa.String(length=60), nullable=False),
        sa.Column("entity_type", sa.String(length=60), nullable=False),
        sa.Column("entity_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.user_id"],
            name=op.f("fk_audit_logs_user_id_users"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("audit_id", name=op.f("pk_audit_logs")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_turkish_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"], unique=False)
    op.create_table(
        "facility_status_history",
        sa.Column("history_id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("facility_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column(
            "old_status",
            sa.Enum("ACIK", "BAKIMDA", "ARIZALI", "KAPALI", name="facilitystatus"),
            nullable=True,
        ),
        sa.Column(
            "new_status",
            sa.Enum("ACIK", "BAKIMDA", "ARIZALI", "KAPALI", name="facilitystatus"),
            nullable=False,
        ),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column("changed_by", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column(
            "changed_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["changed_by"],
            ["users.user_id"],
            name=op.f("fk_facility_status_history_changed_by_users"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["facility_id"],
            ["facilities.facility_id"],
            name=op.f("fk_facility_status_history_facility_id_facilities"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("history_id", name=op.f("pk_facility_status_history")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_turkish_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "fault_reports",
        sa.Column("fault_id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("equipment_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("facility_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("reported_by", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("description", sa.String(length=1000), nullable=False),
        sa.Column(
            "severity", sa.Enum("DUSUK", "ORTA", "YUKSEK", name="faultseverity"), nullable=False
        ),
        sa.Column("affected_qty", sa.Integer(), nullable=True),
        sa.Column(
            "status",
            sa.Enum("ACIK", "INCELEMEDE", "ONARIMDA", "COZULDU", "HURDA", name="faultstatus"),
            server_default="ACIK",
            nullable=False,
        ),
        sa.Column(
            "reported_at",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("resolved_at", sa.DateTime(), nullable=True),
        sa.Column("scrap_requested_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("scrap_requested_at", sa.DateTime(), nullable=True),
        sa.Column("scrap_approved_by", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("scrap_approved_at", sa.DateTime(), nullable=True),
        sa.Column("resolution_note", sa.String(length=1000), nullable=True),
        sa.CheckConstraint(
            "(facility_id IS NULL) <> (equipment_id IS NULL)",
            name=op.f("ck_fault_reports_exactly_one_target"),
        ),
        sa.CheckConstraint(
            "equipment_id IS NULL OR (affected_qty IS NOT NULL AND affected_qty > 0)",
            name=op.f("ck_fault_reports_affected_qty_for_equipment"),
        ),
        sa.ForeignKeyConstraint(
            ["equipment_id"],
            ["equipment.equipment_id"],
            name=op.f("fk_fault_reports_equipment_id_equipment"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["facility_id"],
            ["facilities.facility_id"],
            name=op.f("fk_fault_reports_facility_id_facilities"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reported_by"],
            ["users.user_id"],
            name=op.f("fk_fault_reports_reported_by_users"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["scrap_approved_by"],
            ["users.user_id"],
            name=op.f("fk_fault_reports_scrap_approved_by_users"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["scrap_requested_by"],
            ["users.user_id"],
            name=op.f("fk_fault_reports_scrap_requested_by_users"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("fault_id", name=op.f("pk_fault_reports")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_turkish_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_fault_reports_status", "fault_reports", ["status"], unique=False)
    op.create_table(
        "maintenance_records",
        sa.Column("record_id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("plan_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("facility_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("equipment_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("performed_by", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("maintenance_type", sa.String(length=60), nullable=False),
        sa.Column("maintenance_date", sa.Date(), nullable=False),
        sa.Column("materials_used", sa.String(length=500), nullable=True),
        sa.Column("duration_min", sa.Integer(), nullable=True),
        sa.Column("notes", sa.String(length=1000), nullable=True),
        sa.CheckConstraint(
            "(facility_id IS NULL) <> (equipment_id IS NULL)",
            name=op.f("ck_maintenance_records_exactly_one_target"),
        ),
        sa.CheckConstraint(
            "duration_min > 0", name=op.f("ck_maintenance_records_duration_min_positive")
        ),
        sa.ForeignKeyConstraint(
            ["equipment_id"],
            ["equipment.equipment_id"],
            name=op.f("fk_maintenance_records_equipment_id_equipment"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["facility_id"],
            ["facilities.facility_id"],
            name=op.f("fk_maintenance_records_facility_id_facilities"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["performed_by"],
            ["users.user_id"],
            name=op.f("fk_maintenance_records_performed_by_users"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["maintenance_plans.plan_id"],
            name=op.f("fk_maintenance_records_plan_id_maintenance_plans"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("record_id", name=op.f("pk_maintenance_records")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_turkish_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_maintenance_records_facility_id_maintenance_date",
        "maintenance_records",
        ["facility_id", "maintenance_date"],
        unique=False,
    )
    op.create_table(
        "password_reset_tokens",
        sa.Column("token_id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("user_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("used_at", sa.DateTime(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.user_id"],
            name=op.f("fk_password_reset_tokens_user_id_users"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("token_id", name=op.f("pk_password_reset_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_password_reset_tokens_token_hash")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_turkish_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "alerts",
        sa.Column("alert_id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column(
            "alert_type",
            sa.Enum(
                "DUSUK_STOK", "BAKIM_YAKLASIYOR", "BAKIM_GECIKTI", "IADE_GECIKTI", name="alerttype"
            ),
            nullable=False,
        ),
        sa.Column("equipment_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("facility_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("assignment_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("plan_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("message", sa.String(length=500), nullable=False),
        sa.Column(
            "status",
            sa.Enum("ACIK", "OKUNDU", "COZULDU", name="alertstatus"),
            server_default="ACIK",
            nullable=False,
        ),
        sa.Column(
            "created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["assignment_id"],
            ["assignments.assignment_id"],
            name=op.f("fk_alerts_assignment_id_assignments"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["equipment_id"],
            ["equipment.equipment_id"],
            name=op.f("fk_alerts_equipment_id_equipment"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["facility_id"],
            ["facilities.facility_id"],
            name=op.f("fk_alerts_facility_id_facilities"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["plan_id"],
            ["maintenance_plans.plan_id"],
            name=op.f("fk_alerts_plan_id_maintenance_plans"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("alert_id", name=op.f("pk_alerts")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_turkish_ci",
        mysql_engine="InnoDB",
    )
    op.create_index("ix_alerts_status_alert_type", "alerts", ["status", "alert_type"], unique=False)
    op.create_table(
        "assignment_exceptions",
        sa.Column("exception_id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("person_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("approved_by", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(), server_default=sa.text("CURRENT_TIMESTAMP"), nullable=False
        ),
        sa.Column("used_by_assignment_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("used_at", sa.DateTime(), nullable=True),
        sa.CheckConstraint(
            "(used_by_assignment_id IS NULL AND used_at IS NULL)"
            " OR (used_by_assignment_id IS NOT NULL AND used_at IS NOT NULL)",
            name=op.f("ck_assignment_exceptions_used_fields_together"),
        ),
        sa.ForeignKeyConstraint(
            ["approved_by"],
            ["users.user_id"],
            name=op.f("fk_assignment_exceptions_approved_by_users"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["person_id"],
            ["persons.person_id"],
            name=op.f("fk_assignment_exceptions_person_id_persons"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["used_by_assignment_id"],
            ["assignments.assignment_id"],
            name=op.f("fk_assignment_exceptions_used_by_assignment_id_assignments"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("exception_id", name=op.f("pk_assignment_exceptions")),
        sa.UniqueConstraint(
            "used_by_assignment_id", name=op.f("uq_assignment_exceptions_used_by_assignment_id")
        ),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_turkish_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "assignment_returns",
        sa.Column("return_id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("assignment_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column(
            "return_condition",
            sa.Enum("SAGLAM", "HASARLI", "KAYIP", name="returncondition"),
            nullable=False,
        ),
        sa.Column("return_date", sa.Date(), nullable=False),
        sa.Column("received_by", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("fault_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.CheckConstraint(
            "(return_condition = 'HASARLI' AND fault_id IS NOT NULL)"
            " OR (return_condition <> 'HASARLI' AND fault_id IS NULL)",
            name=op.f("ck_assignment_returns_fault_only_for_damaged"),
        ),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_assignment_returns_quantity_positive")),
        sa.ForeignKeyConstraint(
            ["assignment_id"],
            ["assignments.assignment_id"],
            name=op.f("fk_assignment_returns_assignment_id_assignments"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["fault_id"],
            ["fault_reports.fault_id"],
            name=op.f("fk_assignment_returns_fault_id_fault_reports"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["received_by"],
            ["users.user_id"],
            name=op.f("fk_assignment_returns_received_by_users"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("return_id", name=op.f("pk_assignment_returns")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_turkish_ci",
        mysql_engine="InnoDB",
    )
    op.create_table(
        "stock_movements",
        sa.Column("movement_id", mysql.BIGINT(unsigned=True), autoincrement=True, nullable=False),
        sa.Column("equipment_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column("user_id", mysql.BIGINT(unsigned=True), nullable=False),
        sa.Column(
            "movement_type",
            sa.Enum(
                "GIRIS",
                "CIKIS",
                "ZIMMET",
                "IADE",
                "DUZELTME",
                "HURDA",
                "ARIZA",
                "ONARIM",
                name="movementtype",
            ),
            nullable=False,
        ),
        sa.Column("direction", sa.Enum("ARTI", "EKSI", name="movementdirection"), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column(
            "movement_date",
            sa.DateTime(),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("assignment_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.Column("fault_id", mysql.BIGINT(unsigned=True), nullable=True),
        sa.CheckConstraint(
            "(movement_type = 'DUZELTME' AND direction IS NOT NULL)"
            " OR (movement_type <> 'DUZELTME' AND direction IS NULL)",
            name=op.f("ck_stock_movements_direction_only_for_correction"),
        ),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_stock_movements_quantity_positive")),
        sa.ForeignKeyConstraint(
            ["assignment_id"],
            ["assignments.assignment_id"],
            name=op.f("fk_stock_movements_assignment_id_assignments"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["equipment_id"],
            ["equipment.equipment_id"],
            name=op.f("fk_stock_movements_equipment_id_equipment"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["fault_id"],
            ["fault_reports.fault_id"],
            name=op.f("fk_stock_movements_fault_id_fault_reports"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.user_id"],
            name=op.f("fk_stock_movements_user_id_users"),
            onupdate="RESTRICT",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("movement_id", name=op.f("pk_stock_movements")),
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_turkish_ci",
        mysql_engine="InnoDB",
    )
    op.create_index(
        "ix_stock_movements_equipment_id_movement_date",
        "stock_movements",
        ["equipment_id", "movement_date"],
        unique=False,
    )


def downgrade() -> None:
    # Tables are dropped in reverse dependency order; their indexes go with them (MySQL refuses
    # to drop an index that backs a foreign key while the table still exists).
    op.drop_table("stock_movements")
    op.drop_table("assignment_returns")
    op.drop_table("assignment_exceptions")
    op.drop_table("alerts")
    op.drop_table("password_reset_tokens")
    op.drop_table("maintenance_records")
    op.drop_table("fault_reports")
    op.drop_table("facility_status_history")
    op.drop_table("audit_logs")
    op.drop_table("assignments")
    op.drop_table("users")
    op.drop_table("maintenance_plans")
    op.drop_table("equipment")
    op.drop_table("roles")
    op.drop_table("persons")
    op.drop_table("facilities")
    op.drop_table("categories")
