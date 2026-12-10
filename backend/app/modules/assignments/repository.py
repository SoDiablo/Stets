"""Assignments (persons, assignments, returns, exceptions) — database access.

Owner: Hussam (HUSSAM-ALSHARIF). Filled by: M2-HUS-01 (persons), M2-HUS-02 (assignment),
M2-HUS-03 (returns), M2-HUS-04 (overdue), M2-HUS-05 (exceptions), M2-HUS-06 (history).

Queries only, no business rules. Only this module's service.py imports it.
"""

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.modules.assignments.models import Person, PersonType


def persons_query(
    *,
    q: str | None = None,
    person_type: PersonType | None = None,
    team_unit: str | None = None,
    is_active: bool | None = None,
) -> Select[tuple[Person]]:
    statement = select(Person)
    if q:
        statement = statement.where(Person.full_name.ilike(f"%{q}%"))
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


def add_person(session: Session, person: Person) -> Person:
    session.add(person)
    session.flush()
    return person
