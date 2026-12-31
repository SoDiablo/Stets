"""Member accounts: self-registration, staff creation, person link, one session (P3-K1)."""

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.models import AuditLog, RoleName, User
from app.core.phone import normalize_phone
from app.modules.assignments.models import Person, PersonType
from tests.clients import ApiClient, new_client
from tests.factories import TEST_PASSWORD, make_member, make_person, make_user

MEMBERS = "/api/v1/members"
REGISTER = f"{MEMBERS}/register"
LINKABLE = f"{MEMBERS}/linkable-persons"
ME = "/api/v1/auth/me"


def body(**overrides) -> dict:
    return {
        "full_name": "Elif Şahin",
        "email": "elif@test.local",
        "phone": "0532 111 22 33",
        "password": "Uye-Parola-2026",
        **overrides,
    }


def count(session: Session, model) -> int:
    return session.scalar(select(func.count()).select_from(model))


def login(client: ApiClient, user: User):
    return client.post("/api/v1/auth/login", json={"email": user.email, "password": TEST_PASSWORD})


# --- Self-registration ---------------------------------------------------------------------------


def test_registration_creates_a_member_with_a_new_person(client: ApiClient, db_session: Session):
    response = client.post(REGISTER, json=body(email=" Elif@TEST.local ", phone="+905321112233"))

    assert response.status_code == 201, response.text
    created = response.json()
    assert created["role"]["role_name"] == "UYE"
    assert (created["email"], created["phone"]) == ("elif@test.local", "0532 111 22 33")
    assert "password" not in response.text
    person = db_session.get(Person, created["person_id"])
    assert (person.full_name, person.person_type, person.phone) == (
        "Elif Şahin",
        PersonType.UYE,
        "0532 111 22 33",
    )
    assert client.post(
        "/api/v1/auth/login", json={"email": "elif@test.local", "password": "Uye-Parola-2026"}
    ).is_success


def test_registration_is_audited(client: ApiClient, db_session: Session):
    created = client.post(REGISTER, json=body()).json()

    rows = db_session.scalars(
        select(AuditLog).where(AuditLog.user_id == created["user_id"]).order_by(AuditLog.audit_id)
    ).all()

    assert [row.action for row in rows] == ["PERSON_CREATED", "USER_CREATED"]
    assert rows[1].details["self_registered"] is True
    assert "Uye-Parola-2026" not in str([row.details for row in rows])


@pytest.mark.parametrize("extra", [{"role_id": 1}, {"role": "YONETICI"}, {"person_id": 1}])
def test_registration_accepts_no_role_and_no_person(
    client: ApiClient, db_session: Session, extra: dict
):
    before = count(db_session, User)

    assert client.post(REGISTER, json=body(**extra)).status_code == 400
    assert count(db_session, User) == before


def test_registration_never_links_an_existing_person(client: ApiClient, db_session: Session):
    existing = make_person(db_session, full_name="Elif Şahin", phone="0532 111 22 33")

    created = client.post(REGISTER, json=body()).json()

    assert created["person_id"] != existing.person_id


def test_taken_email_is_409_and_leaves_no_person_behind(client: ApiClient, db_session: Session):
    make_user(db_session, email="elif@test.local")
    persons = count(db_session, Person)

    response = client.post(REGISTER, json=body())

    assert response.status_code == 409
    assert "email" in response.json()["error"]["details"]["fields"]
    assert count(db_session, Person) == persons


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("phone", ""),
        ("phone", "12345"),
        ("phone", "0532 111 22 3x"),
        ("phone", "0132 111 22 33"),
        ("phone", None),
        ("password", "kisa1"),
        ("password", "yalnizharf"),
        ("full_name", "   "),
        ("email", "gecersiz"),
    ],
)
def test_invalid_fields_are_reported(client: ApiClient, field: str, value):
    response = client.post(REGISTER, json=body(**{field: value}))

    assert response.status_code == 400
    assert field in response.json()["error"]["details"]["fields"]


def test_phone_is_required(client: ApiClient):
    without = body()
    del without["phone"]

    assert client.post(REGISTER, json=without).status_code == 400


@pytest.mark.parametrize(
    "value", ["05321112233", "5321112233", "+90 (532) 111-22-33", "0090 532 111 22 33"]
)
def test_phone_forms_are_stored_the_same_way(value: str):
    assert normalize_phone(value) == "0532 111 22 33"


# --- Staff create members -------------------------------------------------------------------------


@pytest.mark.parametrize("role", [RoleName.YONETICI, RoleName.TEKNIK_PERSONEL])
def test_yonetici_and_teknik_create_and_list_members(client_as, db_session: Session, role):
    staff = client_as(role)

    created = staff.post(MEMBERS, json=body())
    listed = staff.get(MEMBERS, params={"q": "şahin"})

    assert created.status_code == 201, created.text
    assert created.json()["role"]["role_name"] == "UYE"
    assert [m["user_id"] for m in listed.json()["items"]] == [created.json()["user_id"]]
    row = db_session.scalars(
        select(AuditLog).where(
            AuditLog.action == "USER_CREATED", AuditLog.entity_id == created.json()["user_id"]
        )
    ).one()
    assert row.user_id == staff.user.user_id


def test_depo_can_neither_create_nor_read_members(depo_client: ApiClient, db_session: Session):
    before = count(db_session, User)

    assert depo_client.post(MEMBERS, json=body()).status_code == 403
    assert depo_client.get(MEMBERS).status_code == 403
    assert depo_client.get(LINKABLE, params={"q": "elif"}).status_code == 403
    assert count(db_session, User) == before


def test_teknik_still_cannot_create_staff(teknik_client: ApiClient):
    assert teknik_client.post("/api/v1/users", json={}).status_code == 403


def test_member_list_holds_no_staff(yonetici_client: ApiClient, db_session: Session):
    member = make_member(db_session)

    items = yonetici_client.get(MEMBERS).json()["items"]

    assert [item["user_id"] for item in items] == [member.user_id]


# --- Linking an existing person -------------------------------------------------------------------


def test_staff_links_an_existing_person_and_fills_the_missing_phone(
    teknik_client: ApiClient, db_session: Session
):
    person = make_person(db_session, phone=None)
    persons = count(db_session, Person)

    response = teknik_client.post(MEMBERS, json=body(person_id=person.person_id))

    assert response.status_code == 201, response.text
    assert response.json()["person_id"] == person.person_id
    assert count(db_session, Person) == persons
    db_session.refresh(person)
    assert (person.phone, person.person_type) == ("0532 111 22 33", PersonType.SPORCU)


def test_linking_keeps_the_phone_the_person_already_has(
    teknik_client: ApiClient, db_session: Session
):
    person = make_person(db_session, phone="0533 999 88 77")

    teknik_client.post(MEMBERS, json=body(person_id=person.person_id))

    db_session.refresh(person)
    assert person.phone == "0533 999 88 77"


@pytest.mark.parametrize(("kind", "status"), [("linked", 409), ("passive", 409), ("unknown", 404)])
def test_unusable_persons_are_refused_and_no_account_is_left(
    yonetici_client: ApiClient, db_session: Session, kind: str, status: int
):
    person_id = {
        "linked": lambda: make_member(db_session).person_id,
        "passive": lambda: make_person(db_session, is_active=False).person_id,
        "unknown": lambda: 999999,
    }[kind]()
    before = count(db_session, User)
    db_session.commit()  # keep the prepared rows; only the failed request is rolled back below

    response = yonetici_client.post(MEMBERS, json=body(person_id=person_id))
    db_session.rollback()  # what closing the request's session does (get_db)

    assert response.status_code == status, response.text
    assert count(db_session, User) == before


def test_linkable_persons_are_active_and_without_an_account(
    teknik_client: ApiClient, db_session: Session
):
    free = make_person(db_session, full_name="Işıl Serbest")
    make_person(db_session, full_name="Işıl Pasif", is_active=False)
    taken = make_person(db_session, full_name="Işıl Bağlı")
    make_member(db_session, taken)

    found = teknik_client.get(LINKABLE, params={"q": "ışıl"}).json()

    assert [person["person_id"] for person in found] == [free.person_id]
    assert teknik_client.get(LINKABLE, params={"q": "ı"}).status_code == 400


def test_a_member_cannot_be_turned_into_staff(yonetici_client: ApiClient, db_session: Session):
    member = make_member(db_session)
    role = yonetici_client.user.role_id

    response = yonetici_client.patch(f"/api/v1/users/{member.user_id}", json={"role_id": role})

    assert response.status_code == 400
    assert response.json()["error"]["details"]["fields"] == {
        "role_id": "Üye hesabının rolü değiştirilemez."
    }


# --- One active session per member ----------------------------------------------------------------


def test_second_member_login_ends_the_first_session(client: ApiClient, db_session: Session):
    member = make_member(db_session)
    second = new_client()

    assert login(client, member).status_code == 200
    assert client.get(ME).status_code == 200
    assert login(second, member).status_code == 200

    assert client.get(ME).status_code == 401
    assert second.get(ME).status_code == 200
    assert second.get(ME).status_code == 200  # the refreshed cookie keeps the version


def test_a_failed_login_does_not_end_the_member_session(client: ApiClient, db_session: Session):
    member = make_member(db_session)
    login(client, member)

    new_client().post("/api/v1/auth/login", json={"email": member.email, "password": "yanlis"})

    assert client.get(ME).status_code == 200


def test_staff_may_use_two_sessions(client: ApiClient, db_session: Session):
    staff = make_user(db_session, RoleName.DEPO_SORUMLUSU)
    second = new_client()

    login(client, staff)
    login(second, staff)

    assert client.get(ME).status_code == 200
    assert second.get(ME).status_code == 200
