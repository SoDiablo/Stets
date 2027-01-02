"""Assignments (persons, assignments, returns, exceptions) — database access.

Owner: Hussam (HUSSAM-ALSHARIF). Filled by: M2-HUS-01 (persons), M2-HUS-02 (assignment),
M2-HUS-03 (returns), M2-HUS-04 (overdue), M2-HUS-05 (exceptions), M2-HUS-06 (history).

Queries only, no business rules. Only this module's service.py imports it.
"""

from collections.abc import Collection
from datetime import date
from types import SimpleNamespace

from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session

from app.core.database import Base
from app.core.models import User
from app.core.phone import phone_contains
from app.core.time import today_local
from app.modules.assignments.models import (
    Assignment,
    AssignmentReturn,
    AssignmentStatus,
    Person,
    PersonType,
)


def persons_query(
    *,
    q: str | None = None,
    person_type: PersonType | None = None,
    team_unit: str | None = None,
    is_active: bool | None = None,
) -> Select[tuple[Person]]:
    statement = select(Person)
    if q:
        by_phone = phone_contains(Person.phone, q)
        by_name = Person.full_name.ilike(f"%{q}%")
        statement = statement.where(by_name if by_phone is None else or_(by_name, by_phone))
    if person_type is not None:
        statement = statement.where(Person.person_type == person_type)
    if team_unit:
        statement = statement.where(Person.team_unit.ilike(f"%{team_unit}%"))
    if is_active is not None:
        statement = statement.where(Person.is_active == is_active)
    return statement


def get_person(session: Session, person_id: int, *, for_update: bool = False) -> Person | None:
    statement = select(Person).where(Person.person_id == person_id)
    return session.scalar(statement.with_for_update() if for_update else statement)


def person_has_account(session: Session, person_id: int) -> bool:
    return session.scalar(select(User.user_id).where(User.person_id == person_id)) is not None


def member_person_ids(session: Session, person_ids: Collection[int]) -> set[int]:
    """Which of these persons are members: type Üye or with a member account."""
    account = select(User.user_id).where(User.person_id == Person.person_id).exists()
    return set(
        session.scalars(
            select(Person.person_id).where(
                Person.person_id.in_(person_ids),
                or_(Person.person_type == PersonType.UYE, account),
            )
        )
    )


def open_assignment_count(session: Session, person_id: int) -> int:
    statement = (
        select(func.count())
        .select_from(Assignment)
        .where(
            Assignment.person_id == person_id,
            Assignment.status.in_([AssignmentStatus.ACIK, AssignmentStatus.GECIKMIS]),
        )
    )
    return session.scalar(statement) or 0


def linked_user(session: Session, person_id: int) -> User | None:
    """The account of this person, locked. Found without a lock first: locking a missing row would
    lock the gap around it and hold up new accounts."""
    user_id = session.scalar(select(User.user_id).where(User.person_id == person_id))
    return None if user_id is None else session.get(User, user_id, with_for_update=True)


def linkable_persons(session: Session, q: str, limit: int) -> list[Person]:
    statement = (
        persons_query(q=q, is_active=True)
        .where(~select(User.user_id).where(User.person_id == Person.person_id).exists())
        .order_by(Person.full_name, Person.person_id)
        .limit(limit)
    )
    return list(session.scalars(statement))


def add_person(session: Session, person: Person) -> Person:
    session.add(person)
    session.flush()
    return person


def add_assignment(session: Session, assignment: Assignment) -> Assignment:
    session.add(assignment)
    session.flush()
    return assignment


def get_assignment(session: Session, assignment_id: int, *, for_update: bool = False):
    statement = select(Assignment).where(Assignment.assignment_id == assignment_id)
    return session.scalar(statement.with_for_update() if for_update else statement)


def overdue_assignment(session: Session, person_id: int, *, for_update: bool = False):
    statement = (
        select(Assignment)
        .where(
            Assignment.person_id == person_id,
            Assignment.status == AssignmentStatus.GECIKMIS,
            Assignment.exception_by_user_id.is_not(None),
            Assignment.exception_consumed_at.is_(None),
        )
        .order_by(Assignment.exception_at.desc(), Assignment.assignment_id.desc())
    )
    return session.scalar(statement.with_for_update() if for_update else statement)


def has_overdue(session: Session, person_id: int) -> bool:
    return (
        session.scalar(
            select(Assignment.assignment_id).where(
                Assignment.person_id == person_id,
                Assignment.status == AssignmentStatus.GECIKMIS,
            )
        )
        is not None
    )


def person_has_open_exception(session: Session, person_id: int) -> bool:
    return overdue_assignment(session, person_id) is not None


def assignment_rows(
    session: Session,
    *,
    status: AssignmentStatus | None = None,
    person_id: int | None = None,
    equipment_id: int | None = None,
    overdue_only: bool = False,
    open_only: bool = False,
    date_from: date | None = None,
    date_to: date | None = None,
    assignment_id: int | None = None,
) -> list[tuple[Assignment, Person, object, User]]:
    equipment = Base.metadata.tables["equipment"]
    statement = (
        select(
            Assignment,
            Person,
            User,
            equipment.c.equipment_id,
            equipment.c.name,
            equipment.c.serial_no,
        )
        .join(Person, Person.person_id == Assignment.person_id)
        .join(equipment, equipment.c.equipment_id == Assignment.equipment_id)
        .join(User, User.user_id == Assignment.issued_by)
    )
    if assignment_id is not None:
        statement = statement.where(Assignment.assignment_id == assignment_id)
    if status is not None:
        statement = statement.where(Assignment.status == status)
    if person_id is not None:
        statement = statement.where(Assignment.person_id == person_id)
    if equipment_id is not None:
        statement = statement.where(Assignment.equipment_id == equipment_id)
    if overdue_only:
        statement = statement.where(
            Assignment.status.in_([AssignmentStatus.ACIK, AssignmentStatus.GECIKMIS]),
            Assignment.due_date < today_local(),
        )
    if open_only:
        statement = statement.where(Assignment.status != AssignmentStatus.KAPANDI)
    if date_from is not None:
        statement = statement.where(Assignment.issue_date >= date_from)
    if date_to is not None:
        statement = statement.where(Assignment.issue_date <= date_to)
    statement = statement.order_by(Assignment.issue_date.desc(), Assignment.assignment_id.desc())
    return [
        (
            assignment,
            person,
            SimpleNamespace(equipment_id=equipment_id, name=name, serial_no=serial_no),
            user,
        )
        for assignment, person, user, equipment_id, name, serial_no in session.execute(
            statement
        ).all()
    ]


def assignment_returns(session: Session, assignment_id: int) -> list[AssignmentReturn]:
    return list(
        session.scalars(
            select(AssignmentReturn)
            .where(AssignmentReturn.assignment_id == assignment_id)
            .order_by(AssignmentReturn.return_date.desc(), AssignmentReturn.return_id.desc())
        )
    )


def add_assignment_return(session: Session, item: AssignmentReturn) -> AssignmentReturn:
    session.add(item)
    session.flush()
    return item


def assignments_query(*, status: AssignmentStatus | None = None) -> Select[tuple[Assignment]]:
    statement = select(Assignment)
    return statement.where(Assignment.status == status) if status is not None else statement


def assignment_counts(session: Session) -> tuple[int, int]:
    active = (
        session.scalar(
            select(func.count())
            .select_from(Assignment)
            .where(Assignment.status.in_([AssignmentStatus.ACIK, AssignmentStatus.GECIKMIS]))
        )
        or 0
    )
    overdue = (
        session.scalar(
            select(func.count())
            .select_from(Assignment)
            .where(Assignment.status == AssignmentStatus.GECIKMIS)
        )
        or 0
    )
    return active, overdue
