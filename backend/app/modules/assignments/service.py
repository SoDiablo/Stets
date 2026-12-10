"""Assignments (persons, assignments, returns, exceptions) — service layer.

Owner: Hussam (HUSSAM-ALSHARIF). Filled by: M2-HUS-01…06.

Business rules live here. Functions other modules call (integration-map, binding
names):
    has_overdue(session, person_id) -> bool
    open_assignment_exists_for_unit(session, equipment_id) -> bool
    get_assigned_qty_by_equipment(session, equipment_ids=None) -> dict[int, int]

Other modules import only this file — never repository.py or models.py.
"""

from typing import Any

from sqlalchemy.orm import Session

from app.core import audit
from app.core.audit import AuditAction
from app.core.errors import NotFoundError
from app.core.models import User
from app.core.pagination import Page, PageParams, apply_sort, paginate
from app.modules.assignments import repository
from app.modules.assignments.models import Person
from app.modules.assignments.schemas import PersonCreate, PersonUpdate

PERSON_NOT_FOUND = "Kişi bulunamadı."


def list_persons(
    session: Session,
    params: PageParams,
    *,
    q: str | None = None,
    person_type=None,
    team_unit: str | None = None,
    is_active: bool | None = None,
) -> Page[Any]:
    statement = apply_sort(
        repository.persons_query(
            q=q, person_type=person_type, team_unit=team_unit, is_active=is_active
        ),
        None,
        {"full_name": Person.full_name, "person_type": Person.person_type},
        default="full_name",
    ).order_by(Person.person_id)
    return paginate(session, statement, params)


def _person_or_404(session: Session, person_id: int) -> Person:
    person = repository.get_person(session, person_id, for_update=True)
    if person is None:
        raise NotFoundError(PERSON_NOT_FOUND)
    return person


def create_person(session: Session, actor: User, data: PersonCreate) -> Person:
    person = repository.add_person(session, Person(**data.model_dump()))
    audit.log(
        session,
        actor.user_id,
        AuditAction.PERSON_CREATED,
        "person",
        person.person_id,
        {"full_name": person.full_name, "person_type": person.person_type},
    )
    session.commit()
    return person


def update_person(session: Session, actor: User, person_id: int, data: PersonUpdate) -> Person:
    person = _person_or_404(session, person_id)
    changes = {
        field: value
        for field, value in data.model_dump(exclude_unset=True).items()
        if value is not None and getattr(person, field) != value
    }
    for field, value in changes.items():
        setattr(person, field, value)
    if changes:
        audit.log(
            session, actor.user_id, AuditAction.PERSON_UPDATED, "person", person.person_id, changes
        )
    session.commit()
    return person


def set_person_status(session: Session, actor: User, person_id: int, is_active: bool) -> Person:
    person = _person_or_404(session, person_id)
    if person.is_active != is_active:
        person.is_active = is_active
        audit.log(
            session,
            actor.user_id,
            AuditAction.PERSON_UPDATED,
            "person",
            person.person_id,
            {"is_active": is_active},
        )
    session.commit()
    return person
