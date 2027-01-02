"""Assignments (persons, assignments, returns, exceptions) — service layer.

Owner: Hussam (HUSSAM-ALSHARIF). Filled by: M2-HUS-01…06.

Business rules live here. Functions other modules call (integration-map, binding
names):
    has_overdue(session, person_id) -> bool
    open_assignment_exists_for_unit(session, equipment_id) -> bool
    get_assigned_qty_by_equipment(session, equipment_ids=None) -> dict[int, int]
    use_booking_right(session, person_id)  (P3-H2, called by reservations)
    issue_assignment / cancel_unused  (P3-H3, called by reservations)
    create_member_person / link_member_person / linkable_persons  (P3-K1, called by users)

Other modules import only this file — never repository.py or models.py.
"""

from collections.abc import Collection, Iterable
from dataclasses import replace
from datetime import date, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core import alerts, audit, deletion
from app.core.audit import AuditAction
from app.core.errors import (
    BusinessRuleError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    ValidationFailedError,
)
from app.core.models import AlertType, RoleName, User
from app.core.pagination import Page, PageParams, apply_sort, paginate
from app.core.phone import mask_phone
from app.core.time import today_local, utc_now
from app.modules.assignments import repository
from app.modules.assignments.models import (
    Assignment,
    AssignmentReturn,
    AssignmentStatus,
    Person,
    PersonType,
    ReturnCondition,
)
from app.modules.assignments.schemas import (
    AssignmentCreate,
    AssignmentReturnCreate,
    PersonCreate,
    PersonOut,
    PersonUpdate,
)

PERSON_ENTITY = "person"

PERSON_NOT_FOUND = "Kişi bulunamadı."
PERSON_ALREADY_LINKED = "Bu kişi kaydı başka bir üye hesabına bağlı."
PHONE_REQUIRED = "Telefon numarası zorunludur."
NO_PHONE_ASSIGNMENT = "Telefon numarası kayıtlı olmayan kişiye zimmet yapılamaz."
NO_PHONE_BOOKING = "Telefon numarası kayıtlı olmayan kişiye randevu yapılamaz."
OVERDUE_BOOKING = (
    "Gecikmiş zimmeti olan üye randevu alamaz. Önce zimmet iade edilmeli veya Yönetici istisna "
    "tanımalıdır."
)
PERSON_ANONYMIZED = "KVKK talebiyle anonimleştirilen kayıt değiştirilemez."
PERSON_PASSIVE = "Pasif kişi kaydına üye hesabı bağlanamaz."


_PERSON_RULE = deletion.Rule(
    Person,
    PERSON_ENTITY,
    name="full_name",
    creation=frozenset({AuditAction.PERSON_CREATED}),
    created_with={"users": lambda _table: sa.true()},  # the member's own account
)


def persons_in_use(session: Session, person_ids: Collection[int]) -> set[int]:
    """#178: persons with a zimmet, an exception or a change; their own account does not count."""
    return deletion.used_ids(session, _PERSON_RULE, person_ids)


def remove_account_person(session: Session, actor: User, person_id: int) -> None:
    """#178: the unused person record of a member account that was just deleted. No commit."""
    deletion.remove_row(
        session,
        actor,
        replace(_PERSON_RULE, created_with={}),
        session.get(Person, person_id, with_for_update=True),
    )


def _equipment_field(equipment: object, name: str) -> Any:
    if hasattr(equipment, name):
        return getattr(equipment, name)
    return equipment._mapping[name]  # type: ignore[attr-defined]


def _hide_member_phones(
    session: Session, viewer: User | None, persons: Iterable[dict[str, Any]]
) -> None:
    """#178: Depo Sorumlusu sees a member's number masked. It is full only where he needs it, on
    the details of an open zimmet. `viewer` None: another module asks."""
    if viewer is None or viewer.role.role_name != RoleName.DEPO_SORUMLUSU:
        return
    persons = list(persons)
    members = repository.member_person_ids(session, {item["person_id"] for item in persons})
    for item in persons:
        if item["person_id"] in members:
            item["phone"] = mask_phone(item["phone"])


def person_view(session: Session, viewer: User, person: Person) -> dict[str, Any]:
    view = PersonOut.model_validate(person).model_dump()
    _hide_member_phones(session, viewer, [view])
    return view


def _assignment_view(
    assignment: Assignment, person: Person, equipment, issued_by: User
) -> dict[str, Any]:
    open_qty = assignment.quantity - assignment.returned_qty
    return {
        "assignment_id": assignment.assignment_id,
        "person": {
            "person_id": person.person_id,
            "full_name": person.full_name,
            "phone": person.phone,
        },
        "equipment": {
            "equipment_id": _equipment_field(equipment, "equipment_id"),
            "name": _equipment_field(equipment, "name"),
            "serial_no": _equipment_field(equipment, "serial_no"),
        },
        "issued_by": {
            "user_id": issued_by.user_id,
            "full_name": issued_by.full_name,
            # A member who checked in is the issuer of the equipment reserved with it (#178).
            "phone": mask_phone(issued_by.phone)
            if issued_by.role.role_name == RoleName.UYE
            else issued_by.phone,
        },
        "quantity": assignment.quantity,
        "returned_qty": assignment.returned_qty,
        "open_qty": open_qty,
        "issue_date": assignment.issue_date,
        "due_date": assignment.due_date,
        "return_date": assignment.return_date,
        "return_condition": assignment.return_condition,
        "status": assignment.status,
        "is_overdue": assignment.status == AssignmentStatus.GECIKMIS
        or (assignment.status == AssignmentStatus.ACIK and assignment.due_date < today_local()),
    }


def list_persons(
    session: Session,
    params: PageParams,
    *,
    viewer: User | None = None,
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
    page = paginate(session, statement, params)
    for person in page.items:
        person.has_open_assignment_exception = repository.person_has_open_exception(
            session, person.person_id
        )
    items = [PersonOut.model_validate(person).model_dump() for person in page.items]
    _hide_member_phones(session, viewer, items)
    return Page(items=items, total=page.total, page=page.page, page_size=page.page_size)


def get_person_assignments(
    session: Session, person_id: int, viewer: User | None = None
) -> dict[str, Any]:
    """`viewer` None: another module asks and gets the person itself."""
    person = repository.get_person(session, person_id)
    if person is None:
        raise NotFoundError(PERSON_NOT_FOUND)
    rows = repository.assignment_rows(session, person_id=person_id)
    assignments = []
    for row in rows:
        item = _assignment_view(*row)
        item["returns"] = repository.assignment_returns(session, row[0].assignment_id)
        assignments.append(item)
    person.has_open_assignment_exception = repository.person_has_open_exception(session, person_id)
    view = person if viewer is None else PersonOut.model_validate(person).model_dump()
    if viewer is not None:
        _hide_member_phones(session, viewer, [view, *(item["person"] for item in assignments)])
    return {"person": view, "assignments": assignments}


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
        PERSON_ENTITY,
        person.person_id,
        {"full_name": person.full_name, "person_type": person.person_type},
    )
    session.commit()
    return person


def update_person(session: Session, actor: User, person_id: int, data: PersonUpdate) -> Person:
    # Account before person, the order of a booking, so the two cannot deadlock.
    account = repository.linked_user(session, person_id)
    _refuse_anonymized(account)
    person = _person_or_404(session, person_id)
    if not (data.phone or person.phone):
        raise ValidationFailedError({"phone": PHONE_REQUIRED})
    _change_person(session, actor.user_id, person, data.model_dump(exclude_unset=True))
    if account is not None and data.phone and account.phone != data.phone:
        change = {"phone": {"old": account.phone, "new": data.phone}}
        account.phone = data.phone
        audit.log(session, actor.user_id, AuditAction.USER_UPDATED, "user", account.user_id, change)
    session.commit()
    return person


def _refuse_anonymized(account: User | None) -> None:
    if account is not None and account.anonymized_at is not None:
        raise ConflictError(PERSON_ANONYMIZED)


def _change_person(session: Session, actor_id: int, person: Person, values: dict[str, Any]) -> None:
    changes = {
        field: value
        for field, value in values.items()
        if value is not None and getattr(person, field) != value
    }
    for field, value in changes.items():
        setattr(person, field, value)
    if changes:
        audit.log(
            session, actor_id, AuditAction.PERSON_UPDATED, PERSON_ENTITY, person.person_id, changes
        )


def set_person_status(session: Session, actor: User, person_id: int, is_active: bool) -> Person:
    _refuse_anonymized(repository.linked_user(session, person_id))
    person = _person_or_404(session, person_id)
    if person.is_active != is_active:
        person.is_active = is_active
        audit.log(
            session,
            actor.user_id,
            AuditAction.PERSON_UPDATED,
            PERSON_ENTITY,
            person.person_id,
            {"is_active": is_active},
        )
    session.commit()
    return person


def create_member_person(session: Session, actor_id: int, full_name: str, phone: str) -> Person:
    """P3-K1: the person record of a new member. In the caller's transaction (no commit)."""
    person = repository.add_person(
        session, Person(full_name=full_name, person_type=PersonType.UYE, phone=phone)
    )
    audit.log(
        session,
        actor_id,
        AuditAction.PERSON_CREATED,
        PERSON_ENTITY,
        person.person_id,
        {"full_name": person.full_name, "person_type": person.person_type},
    )
    return person


def update_member_person(
    session: Session, actor_id: int, person_id: int, *, full_name: str | None, phone: str
) -> None:
    """The person record follows an edit of its member account; `full_name` None = not changed.

    The caller has locked the account and commits.
    """
    person = _person_or_404(session, person_id)
    _change_person(session, actor_id, person, {"full_name": full_name, "phone": phone})


def link_member_person(session: Session, actor_id: int, person_id: int, phone: str) -> Person:
    """P3-K1: an existing active person without an account, for a new member account.

    The record stays as it is; only a missing phone is filled in. No commit.
    """
    person = _person_or_404(session, person_id)
    if repository.person_has_account(session, person_id):
        raise ConflictError(
            PERSON_ALREADY_LINKED, details={"fields": {"person_id": PERSON_ALREADY_LINKED}}
        )
    if not person.is_active:
        raise ConflictError(PERSON_PASSIVE, details={"fields": {"person_id": PERSON_PASSIVE}})
    if not person.phone:
        person.phone = phone
        audit.log(
            session,
            actor_id,
            AuditAction.PERSON_UPDATED,
            PERSON_ENTITY,
            person_id,
            {"phone": phone},
        )
    return person


def open_assignment_count(session: Session, person_id: int) -> int:
    return repository.open_assignment_count(session, person_id)


def anonymize_person(session: Session, person_id: int, name: str) -> list[int]:
    """#178: no name, phone or team left on the person record of an approved KVKK request. Returns
    the person's zimmet numbers. In the caller's transaction, which locked the account."""
    person = _person_or_404(session, person_id)
    person.full_name = name
    person.phone = person.team_unit = None
    person.is_active = False
    return [
        row[0].assignment_id for row in repository.assignment_rows(session, person_id=person_id)
    ]


def linkable_persons(session: Session, q: str, limit: int = 20) -> list[Person]:
    """P3-K1: active persons without an account whose name contains `q`."""
    return repository.linkable_persons(session, q, limit)


def create_assignment(session: Session, actor: User, data: AssignmentCreate) -> dict[str, Any]:
    assignment = issue_assignment(session, actor, data)
    session.commit()
    row = repository.assignment_rows(session, assignment_id=assignment.assignment_id)[0]
    view = _assignment_view(*row)
    _hide_member_phones(session, actor, [view["person"]])
    return view


def issue_assignment(
    session: Session, actor: User, data: AssignmentCreate, *, automatic: bool = False
) -> Assignment:
    """Every zimmet rule and its stock movement, in the caller's transaction (no commit).

    `automatic` (P3-H3): equipment in stock for a reservation. `actor` is whoever books, so their
    role is not checked, and a BR-09 exception is never used up.
    """
    person = _person_or_404(session, data.person_id)
    if not person.is_active:
        raise BusinessRuleError("FR-16", "Pasif kişi yeni zimmet alamaz.")
    if not person.phone:
        raise ConflictError(NO_PHONE_ASSIGNMENT)
    overdue = repository.has_overdue(session, person.person_id)
    if not automatic and actor.role.role_name == RoleName.YONETICI and not overdue:
        raise ForbiddenError("Yönetici yalnızca BR-09 istisnası ile zimmet verebilir.")
    exception_source = None
    if overdue:
        exception_source = repository.overdue_assignment(session, person.person_id, for_update=True)
        if automatic or actor.role.role_name != RoleName.YONETICI or exception_source is None:
            raise BusinessRuleError(
                "BR-09",
                "Bu kişinin gecikmiş zimmeti var. Yeni zimmet için Yönetici onayı gerekir.",
            )
    issue_date = data.issue_date or today_local()
    due_date = data.due_date or issue_date + timedelta(days=30)
    if due_date < issue_date:
        raise BusinessRuleError("BR-06", "Planlanan iade tarihi zimmet tarihinden önce olamaz.")
    from app.modules.inventory import service as inventory_service

    inventory_service.assert_assignable(session, data.equipment_id, data.quantity)
    assignment = repository.add_assignment(
        session,
        Assignment(
            person_id=person.person_id,
            equipment_id=data.equipment_id,
            issued_by=actor.user_id,
            quantity=data.quantity,
            issue_date=issue_date,
            due_date=due_date,
            status=AssignmentStatus.ACIK,
        ),
    )
    if exception_source is not None:
        exception_source.exception_consumed_at = utc_now()
    inventory_service.issue_for_assignment(
        session, data.equipment_id, data.quantity, actor.user_id, assignment.assignment_id
    )
    audit.log(
        session,
        actor.user_id,
        AuditAction.ASSIGNMENT_CREATED,
        "assignment",
        assignment.assignment_id,
        {"quantity": data.quantity},
    )
    return assignment


def use_booking_right(session: Session, person_id: int) -> None:
    """P3-H2: may this person get a new reservation? Call it in the booking's transaction.

    Refused without a phone, and with an overdue assignment (BR-09) unless the Yönetici gave an
    exception. That exception is for one action, a zimmet or a booking: it is used up here. No
    commit, so a booking that fails must roll this back too.
    """
    person = _person_or_404(session, person_id)
    if not person.phone:
        raise ConflictError(NO_PHONE_BOOKING)
    if repository.has_overdue(session, person_id):
        exception_source = repository.overdue_assignment(session, person_id, for_update=True)
        if exception_source is None:
            raise BusinessRuleError("BR-09", OVERDUE_BOOKING)
        exception_source.exception_consumed_at = utc_now()
        session.flush()


def grant_assignment_exception(
    session: Session, actor: User, person_id: int, reason: str
) -> Person:
    person = _person_or_404(session, person_id)
    if not repository.has_overdue(session, person_id):
        raise BusinessRuleError("BR-09", "Bu kişinin açık gecikmiş zimmeti yok.")
    if repository.person_has_open_exception(session, person_id):
        raise BusinessRuleError("BR-09", "Bu kişi için zaten açık bir Yönetici istisnası var.")
    overdue = repository.assignment_rows(
        session, person_id=person_id, status=AssignmentStatus.GECIKMIS
    )[0][0]
    overdue.exception_by_user_id = actor.user_id
    overdue.exception_reason = reason.strip()
    overdue.exception_at = utc_now()
    overdue.exception_consumed_at = None  # a used exception must not block the new one (#144)
    audit.log(
        session,
        actor.user_id,
        AuditAction.ASSIGNMENT_EXCEPTION_GRANTED,
        "assignment",
        overdue.assignment_id,
        {"person_id": person_id, "reason": overdue.exception_reason},
    )
    session.commit()
    person.has_open_assignment_exception = True
    return person


def list_assignments(
    session: Session,
    params: PageParams,
    *,
    viewer: User | None = None,
    status=None,
    person_id: int | None = None,
    equipment_id: int | None = None,
    overdue_only: bool = False,
    open_only: bool = False,
    date_from: date | None = None,
    date_to: date | None = None,
) -> Page[Any]:
    rows = repository.assignment_rows(
        session,
        status=status,
        person_id=person_id,
        equipment_id=equipment_id,
        overdue_only=overdue_only,
        open_only=open_only,
        date_from=date_from,
        date_to=date_to,
    )
    items = [_assignment_view(*row) for row in rows[params.offset :][: params.page_size]]
    _hide_member_phones(session, viewer, [item["person"] for item in items])
    return Page(
        items=items,
        total=len(rows),
        page=params.page,
        page_size=params.page_size,
    )


def get_assignment(
    session: Session, assignment_id: int, viewer: User | None = None
) -> dict[str, Any]:
    rows = repository.assignment_rows(session, assignment_id=assignment_id)
    if not rows:
        raise NotFoundError("Zimmet bulunamadı.")
    assignment, person, equipment, issued_by = rows[0]
    result = _assignment_view(assignment, person, equipment, issued_by)
    result["returns"] = repository.assignment_returns(session, assignment_id)
    if result["open_qty"] == 0:
        _hide_member_phones(session, viewer, [result["person"]])
    return result


def stats(session: Session) -> dict[str, int]:
    active, overdue = repository.assignment_counts(session)
    return {"active_assignments": active, "overdue_assignments": overdue}


def get_assigned_qty_by_equipment(session: Session, equipment_ids=None) -> dict[int, int]:
    from sqlalchemy import func, select

    statement = (
        select(Assignment.equipment_id, func.sum(Assignment.quantity - Assignment.returned_qty))
        .where(Assignment.status.in_([AssignmentStatus.ACIK, AssignmentStatus.GECIKMIS]))
        .group_by(Assignment.equipment_id)
    )
    if equipment_ids is not None:
        statement = statement.where(Assignment.equipment_id.in_(equipment_ids))
    return {equipment_id: int(quantity) for equipment_id, quantity in session.execute(statement)}


def create_return(
    session: Session, actor: User, assignment_id: int, data: AssignmentReturnCreate
) -> tuple[Assignment, AssignmentReturn, int | None]:
    assignment = repository.get_assignment(session, assignment_id, for_update=True)
    if assignment is None:
        raise NotFoundError("Zimmet bulunamadı.")
    item = _record_return(session, actor.user_id, assignment, data)
    session.commit()
    return assignment, item, item.fault_id


def cancel_unused(session: Session, assignment_id: int, user_id: int | None, note: str) -> bool:
    """P3-H3: take back a zimmet that was not handed out yet: everything returns to stock.

    A zimmet has no "cancelled" status, so it is closed by a full SAGLAM return with `note`.
    False (nothing changes) when a return was already recorded. `user_id` None = the system: the
    return needs a user and names whoever issued the zimmet. No commit.
    """
    assignment = repository.get_assignment(session, assignment_id, for_update=True)
    if assignment.returned_qty > 0:
        return False
    _record_return(
        session,
        user_id or assignment.issued_by,
        assignment,
        AssignmentReturnCreate(
            quantity=assignment.quantity, return_condition=ReturnCondition.SAGLAM, note=note
        ),
    )
    return True


def _record_return(
    session: Session, user_id: int, assignment: Assignment, data: AssignmentReturnCreate
) -> AssignmentReturn:
    open_qty = assignment.quantity - assignment.returned_qty
    if data.quantity > open_qty:
        raise BusinessRuleError("BR-07", "İade miktarı açık zimmet miktarını aşamaz.")
    return_date = data.return_date or today_local()
    if return_date < assignment.issue_date or return_date > today_local():
        raise BusinessRuleError(
            "BR-08", "İade tarihi zimmet tarihinden önce veya bugünden sonra olamaz."
        )

    fault_id = None
    if data.return_condition is ReturnCondition.SAGLAM:
        from app.modules.inventory import service as inventory_service

        inventory_service.receive_return(
            session, assignment.equipment_id, data.quantity, user_id, assignment.assignment_id
        )
    elif data.return_condition is ReturnCondition.HASARLI:
        from app.modules.facilities.faults import service as faults_service

        fault_id = faults_service.create_fault_from_return(
            session,
            assignment.equipment_id,
            data.quantity,
            assignment.assignment_id,
            user_id,
            data.fault_description or data.note or "İade sırasında hasar bildirildi.",
            data.severity,
        )

    item = repository.add_assignment_return(
        session,
        AssignmentReturn(
            assignment_id=assignment.assignment_id,
            quantity=data.quantity,
            return_condition=data.return_condition,
            return_date=return_date,
            received_by=user_id,
            fault_id=fault_id,
            note=data.note,
        ),
    )
    assignment.returned_qty += data.quantity
    assignment.return_date = return_date
    assignment.return_condition = data.return_condition
    if assignment.returned_qty == assignment.quantity:
        assignment.status = AssignmentStatus.KAPANDI
        alerts.resolve_alerts(
            session,
            AlertType.IADE_GECIKTI,
            assignment_id=assignment.assignment_id,
        )
    audit.log(
        session,
        user_id,
        AuditAction.ASSIGNMENT_LOST
        if data.return_condition is ReturnCondition.KAYIP
        else AuditAction.ASSIGNMENT_RETURNED,
        "assignment",
        assignment.assignment_id,
        {"quantity": data.quantity, "return_condition": data.return_condition},
    )
    return item
