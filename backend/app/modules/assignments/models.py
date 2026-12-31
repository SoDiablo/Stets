"""Assignment tables: persons, assignments, assignment_returns, assignment_exceptions.

Owner: Hussam.

Columns and constraints are fixed by the shared database schema (created in the initial migration).
Hussam owns this file from Milestone 2 on; column changes follow the schema change procedure.
"""

import enum
from datetime import date, datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import MYSQL_TABLE_OPTIONS, Base, IdType, enum_type, restrict_fk


class PersonType(enum.StrEnum):
    PERSONEL = "PERSONEL"
    SPORCU = "SPORCU"
    UYE = "UYE"  # Proje 3: the person record behind a member account


class AssignmentStatus(enum.StrEnum):
    ACIK = "ACIK"
    GECIKMIS = "GECIKMIS"
    KAPANDI = "KAPANDI"


class ReturnCondition(enum.StrEnum):
    SAGLAM = "SAGLAM"
    HASARLI = "HASARLI"
    KAYIP = "KAYIP"


class Person(Base):
    """Staff member or athlete who receives equipment; never logs in."""

    __tablename__ = "persons"
    __table_args__ = (MYSQL_TABLE_OPTIONS,)

    person_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    full_name: Mapped[str] = mapped_column(sa.String(120), nullable=False)
    person_type: Mapped[PersonType] = mapped_column(enum_type(PersonType), nullable=False)
    team_unit: Mapped[str | None] = mapped_column(sa.String(120))
    phone: Mapped[str | None] = mapped_column(sa.String(30))
    is_active: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default=sa.text("1"))


class Assignment(Base):
    """Zimmet record (never deleted, BR-15). return_* columns hold the latest return (D-03)."""

    __tablename__ = "assignments"
    __table_args__ = (
        sa.CheckConstraint("quantity > 0", name="quantity_positive"),
        sa.CheckConstraint(
            "returned_qty >= 0 AND returned_qty <= quantity", name="returned_qty_range"
        ),  # BR-07
        sa.CheckConstraint("due_date >= issue_date", name="due_not_before_issue"),  # BR-06
        sa.Index("ix_assignments_person_id_status", "person_id", "status"),
        sa.Index("ix_assignments_status_due_date", "status", "due_date"),
        MYSQL_TABLE_OPTIONS,
    )

    assignment_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    equipment_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("equipment.equipment_id"), nullable=False
    )
    person_id: Mapped[int] = mapped_column(IdType, restrict_fk("persons.person_id"), nullable=False)
    issued_by: Mapped[int] = mapped_column(IdType, restrict_fk("users.user_id"), nullable=False)
    quantity: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    returned_qty: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=sa.text("0")
    )
    issue_date: Mapped[date] = mapped_column(sa.Date, nullable=False)
    # Default issue_date + 30 days is applied by the service (BR-06).
    due_date: Mapped[date] = mapped_column(sa.Date, nullable=False)
    return_date: Mapped[date | None] = mapped_column(sa.Date)
    return_condition: Mapped[ReturnCondition | None] = mapped_column(enum_type(ReturnCondition))
    status: Mapped[AssignmentStatus] = mapped_column(
        enum_type(AssignmentStatus), nullable=False, server_default=AssignmentStatus.ACIK.value
    )
    exception_by_user_id: Mapped[int | None] = mapped_column(IdType, restrict_fk("users.user_id"))
    exception_reason: Mapped[str | None] = mapped_column(sa.String(500))
    exception_at: Mapped[datetime | None] = mapped_column(sa.DateTime)
    exception_consumed_at: Mapped[datetime | None] = mapped_column(sa.DateTime)


class AssignmentReturn(Base):
    """One row per (partial) return — insert-only (D-03)."""

    __tablename__ = "assignment_returns"
    __table_args__ = (
        sa.CheckConstraint("quantity > 0", name="quantity_positive"),
        # A damaged return always opens a fault (FR-20, BR-08); other conditions never do.
        sa.CheckConstraint(
            "(return_condition = 'HASARLI' AND fault_id IS NOT NULL)"
            " OR (return_condition <> 'HASARLI' AND fault_id IS NULL)",
            name="fault_only_for_damaged",
        ),
        MYSQL_TABLE_OPTIONS,
    )

    return_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    assignment_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("assignments.assignment_id"), nullable=False
    )
    quantity: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    return_condition: Mapped[ReturnCondition] = mapped_column(
        enum_type(ReturnCondition), nullable=False
    )
    return_date: Mapped[date] = mapped_column(sa.Date, nullable=False)
    received_by: Mapped[int] = mapped_column(IdType, restrict_fk("users.user_id"), nullable=False)
    fault_id: Mapped[int | None] = mapped_column(IdType, restrict_fk("fault_reports.fault_id"))
    note: Mapped[str | None] = mapped_column(sa.String(500))


class AssignmentException(Base):
    """Yönetici exception for a person with an overdue assignment (BR-09, D-07).

    One exception is consumed by exactly one assignment.
    """

    __tablename__ = "assignment_exceptions"
    __table_args__ = (
        sa.CheckConstraint(
            "(used_by_assignment_id IS NULL AND used_at IS NULL)"
            " OR (used_by_assignment_id IS NOT NULL AND used_at IS NOT NULL)",
            name="used_fields_together",
        ),
        MYSQL_TABLE_OPTIONS,
    )

    exception_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    person_id: Mapped[int] = mapped_column(IdType, restrict_fk("persons.person_id"), nullable=False)
    approved_by: Mapped[int] = mapped_column(IdType, restrict_fk("users.user_id"), nullable=False)
    reason: Mapped[str] = mapped_column(sa.String(500), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime, nullable=False, server_default=sa.func.current_timestamp()
    )
    used_by_assignment_id: Mapped[int | None] = mapped_column(
        IdType, restrict_fk("assignments.assignment_id"), unique=True
    )
    used_at: Mapped[datetime | None] = mapped_column(sa.DateTime)
