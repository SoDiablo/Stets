"""Safe delete (#178): only the Yönetici, only a record that was never used, always audited."""

from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import alerts
from app.core.audit import AuditAction
from app.core.database import Base
from app.core.models import AlertType, AuditLog, RoleName, User
from app.core.time import utc_now
from app.modules.assignments.models import Person, PersonType
from app.modules.inventory import service as inventory
from app.modules.inventory.models import Equipment
from app.modules.inventory.schemas import EquipmentCreate
from app.modules.notifications import service as notifications
from app.modules.reservations.models import ReservationStatus
from app.modules.users import service as users
from app.modules.users.schemas import MemberCreate
from tests.clients import ApiClient
from tests.factories import (
    make_access_log,
    make_access_point,
    make_area_equipment_limit,
    make_assignment,
    make_audit_log,
    make_category,
    make_equipment,
    make_facility,
    make_facility_closure,
    make_facility_status_history,
    make_fault_report,
    make_maintenance_plan,
    make_maintenance_record,
    make_member,
    make_person,
    make_plan,
    make_reservation,
    make_stock_movement,
    make_subscription,
    make_user,
)

USED = "Bu kayıt kullanıldığı için silinemez. Pasif yapabilirsiniz."
USED_MEMBER = "Bu kayıt kullanıldığı için silinemez. KVKK talebi ile anonimleştirilebilir."

# kind -> (make an unused record, primary key, entity type, creation audit action)
KINDS: dict[str, tuple[Callable[[Session], Any], str, str, str | None]] = {
    "plans": (make_plan, "plan_id", "subscription_plan", "SUBSCRIPTION_PLAN_CREATED"),
    "users": (
        lambda s: make_user(s, RoleName.DEPO_SORUMLUSU),
        "user_id",
        "user",
        "USER_CREATED",
    ),
    "facilities": (make_facility, "facility_id", "facility", "FACILITY_CREATED"),
    "categories": (make_category, "category_id", "category", None),
    "equipment": (make_equipment, "equipment_id", "equipment", "EQUIPMENT_CREATED"),
    "gates": (make_access_point, "point_id", "access_point", "ACCESS_POINT_CREATED"),
    "closures": (make_facility_closure, "closure_id", "facility_closure", None),
    "maintenance-plans": (
        make_maintenance_plan,
        "plan_id",
        "maintenance_plan",
        "MAINTENANCE_PLAN_CREATED",
    ),
}


def url(kind: str, record_id: int) -> str:
    return f"/api/v1/records/{kind}/{record_id}"


def deletable(client: ApiClient, kind: str, *ids: int) -> list[int]:
    response = client.get(f"/api/v1/records/{kind}/deletable", params={"ids": ids})
    assert response.status_code == 200, response.text
    return response.json()


def row_counts(session: Session) -> dict[str, int]:
    return {
        table.name: session.scalar(select(func.count()).select_from(table))
        for table in Base.metadata.sorted_tables
    }


def assert_used(client: ApiClient, kind: str, record_id: int, message: str = USED) -> None:
    assert deletable(client, kind, record_id) == []
    response = client.delete(url(kind, record_id))
    assert response.status_code == 409, response.text
    assert response.json()["error"]["message"] == message


@pytest.mark.parametrize("kind", KINDS)
def test_an_unused_record_is_deleted_and_nothing_else_changes(
    yonetici_client: ApiClient, db_session: Session, kind: str
):
    make, key, entity, created = KINDS[kind]
    record = make(db_session)
    record_id, table = getattr(record, key), record.__tablename__
    if created:
        make_audit_log(
            db_session,
            make_user(db_session),
            action=created,
            entity_type=entity,
            entity_id=record_id,
        )
    before = row_counts(db_session)

    assert deletable(yonetici_client, kind, record_id, 999_999) == [record_id]
    response = yonetici_client.delete(url(kind, record_id))

    assert response.status_code == 204, response.text
    after = row_counts(db_session)
    assert {name for name in before if before[name] != after[name]} == {table, "audit_logs"}
    assert after[table] == before[table] - 1
    assert after["audit_logs"] == before["audit_logs"] + 1
    entry = db_session.scalars(select(AuditLog).order_by(AuditLog.audit_id.desc())).first()
    assert (entry.action, entry.entity_type, entry.entity_id) == (
        "RECORD_DELETED",
        entity,
        record_id,
    )
    assert entry.user_id == yonetici_client.user.user_id
    assert entry.details["name"]
    assert entry.details["record"][key] == record_id
    assert not {"password_hash", "code"} & entry.details["record"].keys()
    assert yonetici_client.delete(url(kind, record_id)).status_code == 404


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("role", [r for r in RoleName if r != RoleName.YONETICI])
def test_every_other_role_gets_403(client_as, db_session: Session, kind: str, role: RoleName):
    make, key, _entity, _created = KINDS[kind]
    record_id = getattr(make(db_session), key)
    user = make_member(db_session) if role == RoleName.UYE else make_user(db_session, role)
    client = client_as(user=user)

    assert client.delete(url(kind, record_id)).status_code == 403
    assert client.get(f"/api/v1/records/{kind}/deletable?ids={record_id}").status_code == 403


@pytest.mark.parametrize("kind", KINDS)
def test_audit_history_without_a_foreign_key_counts_as_use(
    yonetici_client: ApiClient, db_session: Session, kind: str
):
    make, key, entity, _created = KINDS[kind]
    record_id = getattr(make(db_session), key)
    make_audit_log(
        db_session,
        yonetici_client.user,
        action=AuditAction.USER_UPDATED,
        entity_type=entity,
        entity_id=record_id,
    )

    assert_used(yonetici_client, kind, record_id)


@pytest.mark.parametrize("kind", KINDS)
def test_a_notification_about_the_record_counts_as_use(
    yonetici_client: ApiClient, db_session: Session, kind: str
):
    make, key, entity, _created = KINDS[kind]
    record_id = getattr(make(db_session), key)
    notifications.notify_user(
        db_session,
        yonetici_client.user.user_id,
        "Başlık",
        "Mesaj",
        entity_type=entity,
        entity_id=record_id,
    )

    assert_used(yonetici_client, kind, record_id)


def test_audit_of_another_entity_with_the_same_number_does_not_count(
    yonetici_client: ApiClient, db_session: Session
):
    plan = make_plan(db_session)
    make_audit_log(db_session, yonetici_client.user, entity_type="facility", entity_id=plan.plan_id)

    assert yonetici_client.delete(url("plans", plan.plan_id)).status_code == 204


def test_a_user_who_did_something_cannot_be_deleted(
    yonetici_client: ApiClient, db_session: Session
):
    """Actions BY the user, on any record."""
    staff = make_user(db_session, RoleName.TEKNIK_PERSONEL)
    make_audit_log(
        db_session, staff, action=AuditAction.FACILITY_CREATED, entity_type="facility", entity_id=1
    )

    assert_used(yonetici_client, "users", staff.user_id)


def test_nobody_deletes_their_own_account(yonetici_client: ApiClient, db_session: Session):
    me = yonetici_client.user
    make_audit_log(
        db_session, me, action=AuditAction.LOGIN_SUCCESS, entity_type="user", entity_id=me.user_id
    )

    assert_used(yonetici_client, "users", me.user_id)


@pytest.mark.parametrize(
    ("kind", "key", "make", "use"),
    [
        ("plans", "plan_id", make_plan, lambda s, r: make_subscription(s, plan_id=r.plan_id)),
        ("facilities", "facility_id", make_facility, lambda s, r: make_reservation(s, r)),
        ("facilities", "facility_id", make_facility, lambda s, r: make_facility_closure(s, r)),
        ("facilities", "facility_id", make_facility, lambda s, r: make_maintenance_plan(s, r)),
        (
            "facilities",
            "facility_id",
            make_facility,
            lambda s, r: make_fault_report(s, facility_id=r.facility_id),
        ),
        (
            "facilities",
            "facility_id",
            make_facility,
            lambda s, r: make_facility_status_history(s, r),
        ),
        ("categories", "category_id", make_category, lambda s, r: make_equipment(s, r)),
        (
            "equipment",
            "equipment_id",
            make_equipment,
            lambda s, r: make_assignment(s, equipment=r),
        ),
        ("equipment", "equipment_id", make_equipment, lambda s, r: make_stock_movement(s, r)),
        (
            "equipment",
            "equipment_id",
            make_equipment,
            lambda s, r: make_area_equipment_limit(s, equipment_id=r.equipment_id),
        ),
        (
            "gates",
            "point_id",
            make_access_point,
            lambda s, r: make_access_log(s, point_id=r.point_id),
        ),
        (
            "maintenance-plans",
            "plan_id",
            make_maintenance_plan,
            lambda s, r: make_maintenance_record(s, plan_id=r.plan_id),
        ),
    ],
    ids=lambda value: value if isinstance(value, str) else "",
)
def test_a_used_record_is_refused(
    yonetici_client: ApiClient, db_session: Session, kind: str, key: str, make: Any, use: Any
):
    record = make(db_session)
    use(db_session, record)

    assert_used(yonetici_client, kind, getattr(record, key))


@pytest.mark.parametrize(
    "use",
    [
        lambda s, m: make_reservation(s, member=m),
        lambda s, m: make_subscription(s, m),
        lambda s, m: make_access_log(s, m),
        lambda s, m: make_assignment(s, person=s.get(Person, m.person_id)),
    ],
    ids=["reservation", "subscription", "entry", "zimmet"],
)
def test_a_used_member_is_refused_with_the_kvkk_hint(
    yonetici_client: ApiClient, db_session: Session, use: Any
):
    member = make_member(db_session)
    use(db_session, member)

    assert_used(yonetici_client, "users", member.user_id, USED_MEMBER)


def member_body(**overrides: Any) -> MemberCreate:
    return MemberCreate(
        **{
            "full_name": "Yanlış Kayıt",
            "email": "yanlis@test.local",
            "phone": "0532 111 22 33",
            "password": "Uye-Parola-2026",
            **overrides,
        }
    )


def test_an_unused_member_goes_with_the_person_record_opened_for_it(
    yonetici_client: ApiClient, db_session: Session
):
    member = users.create_member(db_session, yonetici_client.user, member_body())
    user_id, person_id = member.user_id, member.person_id

    assert yonetici_client.delete(url("users", user_id)).status_code == 204

    assert db_session.get(User, user_id) is None
    assert db_session.get(Person, person_id) is None


def test_a_person_that_existed_before_the_account_stays(
    yonetici_client: ApiClient, db_session: Session
):
    person = make_person(db_session, person_type=PersonType.SPORCU)
    member = users.create_member(
        db_session, yonetici_client.user, member_body(person_id=person.person_id)
    )

    assert yonetici_client.delete(url("users", member.user_id)).status_code == 204
    assert db_session.get(Person, person.person_id) is not None


def product(**overrides: Any) -> EquipmentCreate:
    values = {"name": "Yanlış Ürün", "track_type": "SAYIMLI", "unit": "adet", "min_stock": 5}
    return EquipmentCreate(**{**values, "initial_qty": 3, **overrides})


def test_the_opening_stock_and_its_alert_go_with_the_product(
    yonetici_client: ApiClient, db_session: Session
):
    depo = make_user(db_session, RoleName.DEPO_SORUMLUSU)
    category = make_category(db_session)
    created = inventory.create_equipment(
        db_session, depo, product(category_id=category.category_id)
    )

    response = yonetici_client.delete(url("equipment", created["equipment_id"]))

    assert response.status_code == 204, response.text
    assert db_session.get(Equipment, created["equipment_id"]) is None


def test_a_second_movement_with_the_opening_note_counts_as_use(
    yonetici_client: ApiClient, db_session: Session
):
    item = make_equipment(db_session)
    for _ in range(2):
        make_stock_movement(db_session, item, note=inventory.INITIAL_QTY_NOTE)

    assert_used(yonetici_client, "equipment", item.equipment_id)


def test_the_alert_of_an_unused_maintenance_plan_goes_with_it(
    yonetici_client: ApiClient, db_session: Session
):
    plan = make_maintenance_plan(db_session)
    alerts.raise_alert(db_session, AlertType.BAKIM_YAKLASIYOR, "Bakım", plan_id=plan.plan_id)

    assert yonetici_client.delete(url("maintenance-plans", plan.plan_id)).status_code == 204


def test_a_closure_that_started_or_postponed_something_stays(
    yonetici_client: ApiClient, db_session: Session
):
    now = utc_now()
    started = make_facility_closure(
        db_session, starts_at=now - timedelta(hours=1), ends_at=now + timedelta(hours=1)
    )
    area = make_facility(db_session)
    postponing = make_facility_closure(db_session, area)
    make_reservation(
        db_session,
        area,
        starts_at=postponing.starts_at,
        ends_at=postponing.starts_at + timedelta(hours=1),
        status=ReservationStatus.ERTELENDI,
    )
    of_plan = make_facility_closure(db_session, plan_id=make_maintenance_plan(db_session).plan_id)

    for closure in (started, postponing, of_plan):
        assert_used(yonetici_client, "closures", closure.closure_id)


def test_an_unknown_kind_or_a_kept_record_type_is_400(yonetici_client: ApiClient):
    for kind in ("payments", "audit-logs", "reservations", "entries", "assignments", "notes"):
        assert yonetici_client.delete(url(kind, 1)).status_code == 400, kind
