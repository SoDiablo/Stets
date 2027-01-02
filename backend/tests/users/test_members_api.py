"""Member accounts: self-registration, staff creation, person link, one session (P3-K1)."""

from datetime import timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ConflictError, TooManyRequestsError
from app.core.models import AuditLog, RoleName, User
from app.core.phone import normalize_phone
from app.core.privacy import NOTICE_VERSION
from app.core.time import utc_now
from app.modules.assignments.models import Person, PersonType
from app.modules.users import service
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


def registration(**overrides) -> dict:
    return body(privacy_notice_version=NOTICE_VERSION, **overrides)


def count(session: Session, model) -> int:
    return session.scalar(select(func.count()).select_from(model))


def login(client: ApiClient, user: User):
    return client.post("/api/v1/auth/login", json={"email": user.email, "password": TEST_PASSWORD})


# --- Self-registration ---------------------------------------------------------------------------


def test_registration_creates_a_member_with_a_new_person(client: ApiClient, db_session: Session):
    response = client.post(
        REGISTER, json=registration(email=" Elif@TEST.local ", phone="+905321112233")
    )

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
    created = client.post(REGISTER, json=registration()).json()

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

    assert client.post(REGISTER, json=registration(**extra)).status_code == 400
    assert count(db_session, User) == before


def test_registration_never_links_an_existing_person(client: ApiClient, db_session: Session):
    existing = make_person(db_session, full_name="Elif Şahin", phone="0532 111 22 33")

    created = client.post(REGISTER, json=registration()).json()

    assert created["person_id"] != existing.person_id


def test_taken_email_is_409_and_leaves_no_person_behind(client: ApiClient, db_session: Session):
    make_user(db_session, email="elif@test.local")
    persons = count(db_session, Person)

    response = client.post(REGISTER, json=registration())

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
        ("phone", "+90 132 111 22 33"),
        ("phone", "+4915"),
        ("phone", "+0915123456789"),
        ("phone", "+4915123456789012"),
        ("phone", "4915123456789"),
        ("password", "kisa1"),
        ("password", "yalnizharf"),
        ("full_name", "   "),
        ("email", "gecersiz"),
    ],
)
def test_invalid_fields_are_reported(client: ApiClient, field: str, value):
    response = client.post(REGISTER, json=registration(**{field: value}))

    assert response.status_code == 400
    assert field in response.json()["error"]["details"]["fields"]


def test_registration_needs_the_current_privacy_notice(client: ApiClient, db_session: Session):
    """#178: the version and the time of the confirmation are stored."""
    assert client.post(REGISTER, json=body()).status_code == 400
    assert client.post(REGISTER, json=body(privacy_notice_version="0.1")).status_code == 400

    user_id = client.post(REGISTER, json=registration()).json()["user_id"]

    user = db_session.get(User, user_id)
    assert user.privacy_notice_version == NOTICE_VERSION
    assert user.privacy_notice_at is not None


def test_phone_is_required(client: ApiClient):
    without = registration()
    del without["phone"]

    assert client.post(REGISTER, json=without).status_code == 400


@pytest.mark.parametrize(
    "value", ["05321112233", "5321112233", "+90 (532) 111-22-33", "0090 532 111 22 33"]
)
def test_phone_forms_are_stored_the_same_way(value: str):
    assert normalize_phone(value) == "0532 111 22 33"


@pytest.mark.parametrize(
    ("value", "stored"),
    [
        ("+49 (151) 234-56789", "+4915123456789"),
        ("+1 202 555 0123", "+12025550123"),
        ("+971501234567", "+971501234567"),
    ],
)
def test_international_phones_are_accepted(client: ApiClient, value: str, stored: str):
    response = client.post(REGISTER, json=registration(phone=value))

    assert response.status_code == 201, response.text
    assert response.json()["phone"] == stored


def test_sixth_registration_in_an_hour_is_429(
    client: ApiClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
):
    now = utc_now()
    monkeypatch.setattr(service, "utc_now", lambda: now)
    for n in range(5):
        assert client.post(REGISTER, json=registration(email=f"u{n}@test.local")).status_code == 201
    before = count(db_session, User)

    refused = client.post(REGISTER, json=registration(email="u5@test.local"))

    assert refused.status_code == 429
    assert refused.json()["error"] == {
        "code": "TOO_MANY_REQUESTS",
        "message": "Bu ağdan çok fazla kayıt denemesi yapıldı. 60 dakika sonra tekrar deneyin.",
        "details": {"remaining_minutes": 60},
    }
    assert count(db_session, User) == before

    monkeypatch.setattr(service, "utc_now", lambda: now + timedelta(hours=1))
    assert client.post(REGISTER, json=registration(email="u5@test.local")).status_code == 201


def test_the_registration_limit_is_per_ip_and_forgets_old_addresses(
    monkeypatch: pytest.MonkeyPatch,
):
    now = utc_now()
    monkeypatch.setattr(service, "utc_now", lambda: now)
    for _ in range(5):
        service.limit_registrations("10.0.0.1")
    with pytest.raises(TooManyRequestsError):
        service.limit_registrations("10.0.0.1")

    service.limit_registrations("10.0.0.2")  # another address is not affected

    monkeypatch.setattr(service, "utc_now", lambda: now + timedelta(hours=2))
    service.limit_registrations("10.0.0.3")
    assert set(service._register_attempts) == {"10.0.0.3"}


def test_malformed_requests_and_staff_do_not_use_the_registration_limit(
    client: ApiClient, teknik_client: ApiClient
):
    for n in range(6):
        assert client.post(REGISTER, json=registration(phone="1")).status_code == 400
        created = teknik_client.post(MEMBERS, json=body(email=f"s{n}@test.local"))
        assert created.status_code == 201

    assert client.post(REGISTER, json=registration()).status_code == 201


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


def test_passive_members_can_be_left_out(yonetici_client: ApiClient, db_session: Session):
    active = make_member(db_session)
    passive = make_member(db_session)
    passive.is_active = False
    db_session.commit()

    def ids(**params) -> set[int]:
        items = yonetici_client.get(MEMBERS, params=params).json()["items"]
        return {item["user_id"] for item in items}

    assert ids(is_active=True) == {active.user_id}
    assert ids() == {active.user_id, passive.user_id}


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


def test_members_are_found_by_phone(teknik_client: ApiClient, db_session: Session):
    member = make_member(db_session, full_name="Elif Şahin", phone="0532 111 22 33")
    make_member(db_session, full_name="Başka Üye", phone="0533 444 55 66")

    found = teknik_client.get(MEMBERS, params={"q": "+90 532 111"}).json()

    assert [item["user_id"] for item in found["items"]] == [member.user_id]


# --- Editing a member (#116) ----------------------------------------------------------------------


def audit_rows(session: Session, action: str) -> list[AuditLog]:
    return list(session.scalars(select(AuditLog).where(AuditLog.action == action)))


@pytest.mark.parametrize("role", [RoleName.YONETICI, RoleName.TEKNIK_PERSONEL])
def test_desk_edits_name_and_phone_on_account_and_person(client_as, db_session: Session, role):
    person = make_person(db_session, full_name="Elif Şahin", phone=None)
    member = make_member(db_session, person, full_name="Elif Şahin", phone="0532 111 22 33")

    response = client_as(role).patch(
        f"{MEMBERS}/{member.user_id}",
        json={"full_name": " Elif  Yılmaz ", "phone": "+90 (533) 444-55-66"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["phone"] == "0533 444 55 66"
    db_session.refresh(member)
    db_session.refresh(person)
    assert (member.full_name, member.phone) == ("Elif Yılmaz", "0533 444 55 66")
    assert (person.full_name, person.phone) == ("Elif Yılmaz", "0533 444 55 66")
    (user_row,) = audit_rows(db_session, "USER_UPDATED")
    (person_row,) = audit_rows(db_session, "PERSON_UPDATED")
    assert user_row.entity_id == member.user_id
    assert person_row.entity_id == person.person_id


def test_a_member_edit_without_a_change_writes_nothing(teknik_client, db_session: Session):
    person = make_person(db_session, phone="0532 111 22 33")
    member = make_member(db_session, person, phone="0532 111 22 33")

    response = teknik_client.patch(
        f"{MEMBERS}/{member.user_id}", json={"full_name": member.full_name, "phone": member.phone}
    )

    assert response.status_code == 200
    assert audit_rows(db_session, "USER_UPDATED") == audit_rows(db_session, "PERSON_UPDATED") == []


def test_depo_and_members_cannot_edit_a_member(depo_client, client_as, db_session: Session):
    member = make_member(db_session)
    body = {"full_name": "Başka Ad", "phone": "0533 444 55 66"}

    for client in (depo_client, client_as(user=member)):
        assert client.patch(f"{MEMBERS}/{member.user_id}", json=body).status_code == 403
    db_session.refresh(member)
    assert member.full_name != "Başka Ad"


@pytest.mark.parametrize(
    "change",
    [{"phone": "123"}, {"phone": ""}, {"full_name": " "}, {"role_id": 1}, {"email": "a@b.co"}],
)
def test_member_edit_is_validated(teknik_client, db_session: Session, change):
    member = make_member(db_session, phone="0532 111 22 33")
    body = {"full_name": "Yeni Ad", "phone": "0533 444 55 66", **change}

    assert teknik_client.patch(f"{MEMBERS}/{member.user_id}", json=body).status_code == 400
    db_session.refresh(member)
    assert member.phone == "0532 111 22 33"


def test_staff_accounts_are_not_edited_as_members(teknik_client, db_session: Session):
    staff = make_user(db_session, RoleName.DEPO_SORUMLUSU)
    body = {"full_name": "Yeni Ad", "phone": "0533 444 55 66"}

    for user_id in (staff.user_id, 999999):
        assert teknik_client.patch(f"{MEMBERS}/{user_id}", json=body).status_code == 404


def test_account_and_person_are_saved_together_or_not_at_all(
    yonetici_client, db_session: Session, monkeypatch
):
    member = make_member(db_session, phone="0532 111 22 33")
    db_session.commit()

    def fail(*_args, **_kwargs):
        raise ConflictError("Olmadı.")

    monkeypatch.setattr("app.modules.assignments.service.update_member_person", fail)
    response = yonetici_client.patch(
        f"{MEMBERS}/{member.user_id}", json={"full_name": "Yeni Ad", "phone": "0533 444 55 66"}
    )

    assert response.status_code == 409
    db_session.rollback()
    db_session.refresh(member)
    assert member.phone == "0532 111 22 33"
