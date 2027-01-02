"""User management API: AT-FR-04, AT-BR-16, AT-BR-17 (user part), FR-42 user actions.

Owner: Kusai — M2-KUS-01.
"""

from collections.abc import Callable

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import AuditLog, RoleName, User
from app.core.security import verify_password
from tests.clients import ApiClient
from tests.factories import TEST_PASSWORD, make_user, role_id

USERS = "/api/v1/users"
NEW_PASSWORD = "Yeni-Parola-2026"


def audit_rows(session: Session, entity_id: int, action: str | None = None) -> list[AuditLog]:
    statement = select(AuditLog).where(
        AuditLog.entity_type == "user", AuditLog.entity_id == entity_id
    )
    if action is not None:
        statement = statement.where(AuditLog.action == action)
    return list(session.scalars(statement.order_by(AuditLog.audit_id)))


def new_user_body(session: Session, **overrides) -> dict:
    body = {
        "full_name": "Ayşe Yılmaz",
        "email": "ayse.yilmaz@stets.local",
        "phone": "0532 111 22 33",
        "role_id": role_id(session, RoleName.DEPO_SORUMLUSU),
        "password": NEW_PASSWORD,
    }
    body.update(overrides)
    return body


def login(client: ApiClient, email: str, password: str):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


# --- AT-FR-04: create, change role, deactivate, reactivate ---------------------------------------


def test_at_fr_04_yonetici_creates_a_user_who_can_log_in(
    yonetici_client: ApiClient, client: ApiClient, db_session: Session
):
    response = yonetici_client.post(
        USERS, json=new_user_body(db_session, email="  Ayse.Yilmaz@STETS.local ")
    )

    assert response.status_code == 201
    body = response.json()
    assert body["full_name"] == "Ayşe Yılmaz"
    assert body["email"] == "ayse.yilmaz@stets.local"
    assert body["role"]["role_name"] == "DEPO_SORUMLUSU"
    assert body["is_active"] is True
    assert body["locked_until"] is None
    assert body["created_at"].endswith("Z")
    assert "password" not in body and "password_hash" not in body

    stored = db_session.get(User, body["user_id"])
    assert stored.password_hash != NEW_PASSWORD
    assert verify_password(NEW_PASSWORD, stored.password_hash)
    assert login(client, "ayse.yilmaz@stets.local", NEW_PASSWORD).status_code == 200


def test_at_fr_04_yonetici_changes_the_role(yonetici_client: ApiClient, db_session: Session):
    target = make_user(db_session, RoleName.DEPO_SORUMLUSU)

    response = yonetici_client.patch(
        f"{USERS}/{target.user_id}",
        json={"role_id": role_id(db_session, RoleName.TEKNIK_PERSONEL)},
    )

    assert response.status_code == 200
    assert response.json()["role"]["role_name"] == "TEKNIK_PERSONEL"
    [row] = audit_rows(db_session, target.user_id, "USER_ROLE_CHANGED")
    assert row.user_id == yonetici_client.user.user_id
    assert row.details == {"old": "DEPO_SORUMLUSU", "new": "TEKNIK_PERSONEL"}


def test_new_role_applies_to_an_open_session_on_the_next_request(
    yonetici_client: ApiClient, client_as: Callable[..., ApiClient], db_session: Session
):
    target = make_user(db_session, RoleName.TEKNIK_PERSONEL)
    target_client = client_as(user=target)
    assert target_client.get("/api/v1/auth/me").json()["role"]["role_name"] == "TEKNIK_PERSONEL"

    yonetici_client.patch(
        f"{USERS}/{target.user_id}", json={"role_id": role_id(db_session, RoleName.YONETICI)}
    )

    assert target_client.get(USERS).status_code == 200


def test_at_fr_04_deactivate_and_reactivate(
    yonetici_client: ApiClient, client: ApiClient, db_session: Session
):
    target = make_user(db_session, RoleName.DEPO_SORUMLUSU)
    url = f"{USERS}/{target.user_id}/status"

    passive = yonetici_client.patch(url, json={"is_active": False})
    assert passive.status_code == 200
    assert passive.json()["is_active"] is False
    blocked = login(client, target.email, TEST_PASSWORD)
    assert blocked.status_code == 403
    assert blocked.json()["error"]["code"] == "ACCOUNT_INACTIVE"

    active = yonetici_client.patch(url, json={"is_active": True})
    assert active.status_code == 200
    assert active.json()["is_active"] is True
    assert login(client, target.email, TEST_PASSWORD).status_code == 200

    rows = audit_rows(db_session, target.user_id, "USER_STATUS_CHANGED")
    assert [row.details for row in rows] == [{"is_active": False}, {"is_active": True}]


def test_at_fr_04_duplicate_email_is_409(yonetici_client: ApiClient, db_session: Session):
    existing = make_user(db_session, RoleName.TEKNIK_PERSONEL, email="zeynep@stets.local")

    response = yonetici_client.post(
        USERS, json=new_user_body(db_session, email="ZEYNEP@stets.local")
    )

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "CONFLICT"
    assert error["details"]["fields"]["email"]
    assert db_session.scalar(select(User).where(User.email == "zeynep@stets.local")) is existing


def test_changing_email_to_one_in_use_is_409(yonetici_client: ApiClient, db_session: Session):
    make_user(db_session, email="ahmet.demir@stets.local")
    target = make_user(db_session, RoleName.DEPO_SORUMLUSU)

    response = yonetici_client.patch(
        f"{USERS}/{target.user_id}", json={"email": "Ahmet.Demir@stets.local"}
    )

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"


def test_keeping_the_own_email_is_not_a_conflict(yonetici_client: ApiClient, db_session: Session):
    target = make_user(db_session, RoleName.DEPO_SORUMLUSU)

    response = yonetici_client.patch(
        f"{USERS}/{target.user_id}", json={"email": target.email, "full_name": "Can Kaya"}
    )

    assert response.status_code == 200
    [row] = audit_rows(db_session, target.user_id, "USER_UPDATED")
    assert row.details == {"full_name": {"old": "Test Kullanıcı", "new": "Can Kaya"}}


def test_edit_name_and_email_writes_one_audit_row(yonetici_client: ApiClient, db_session: Session):
    target = make_user(db_session, RoleName.DEPO_SORUMLUSU, email="eski@stets.local")

    response = yonetici_client.patch(
        f"{USERS}/{target.user_id}",
        json={"full_name": "  Elif   Şahin ", "email": "Elif.Sahin@stets.local"},
    )

    assert response.status_code == 200
    assert response.json()["full_name"] == "Elif Şahin"
    assert response.json()["email"] == "elif.sahin@stets.local"
    assert [row.action for row in audit_rows(db_session, target.user_id)] == ["USER_UPDATED"]


def test_unchanged_values_write_no_audit_row(yonetici_client: ApiClient, db_session: Session):
    target = make_user(db_session, RoleName.DEPO_SORUMLUSU)

    assert yonetici_client.patch(f"{USERS}/{target.user_id}", json={}).status_code == 200
    assert (
        yonetici_client.patch(
            f"{USERS}/{target.user_id}/status", json={"is_active": True}
        ).status_code
        == 200
    )
    assert audit_rows(db_session, target.user_id) == []


def test_create_writes_user_created(yonetici_client: ApiClient, db_session: Session):
    created = yonetici_client.post(USERS, json=new_user_body(db_session)).json()

    [row] = audit_rows(db_session, created["user_id"])
    assert row.action == "USER_CREATED"
    assert row.user_id == yonetici_client.user.user_id
    assert row.details == {"email": "ayse.yilmaz@stets.local", "role": "DEPO_SORUMLUSU"}


# --- AT-BR-16: no delete, passive user locked out, open session ends -----------------------------


def test_at_br_16_open_session_of_a_deactivated_user_ends(
    yonetici_client: ApiClient, client_as: Callable[..., ApiClient], db_session: Session
):
    target = make_user(db_session, RoleName.DEPO_SORUMLUSU)
    target_client = client_as(user=target)
    assert target_client.get("/api/v1/auth/me").status_code == 200

    yonetici_client.patch(f"{USERS}/{target.user_id}/status", json={"is_active": False})

    response = target_client.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_at_br_16_users_cannot_be_deleted(yonetici_client: ApiClient, db_session: Session):
    target = make_user(db_session, RoleName.DEPO_SORUMLUSU)

    response = yonetici_client.delete(f"{USERS}/{target.user_id}")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "METHOD_NOT_ALLOWED"
    assert db_session.get(User, target.user_id) is not None


# --- D-29 (team policy): a Yönetici cannot lock themselves out -----------------------------------


def test_own_account_cannot_be_made_passive(yonetici_client: ApiClient, db_session: Session):
    me = yonetici_client.user

    response = yonetici_client.patch(f"{USERS}/{me.user_id}/status", json={"is_active": False})

    assert response.status_code == 409
    error = response.json()["error"]
    assert (error["code"], error["rule"]) == ("BUSINESS_RULE", "BR-16")
    assert error["message"] == "Kendi hesabınızı pasife alamazsınız."
    assert db_session.get(User, me.user_id).is_active is True
    assert audit_rows(db_session, me.user_id) == []


def test_own_role_cannot_be_changed(yonetici_client: ApiClient, db_session: Session):
    me = yonetici_client.user

    response = yonetici_client.patch(
        f"{USERS}/{me.user_id}",
        json={"full_name": "Yeni Ad", "role_id": role_id(db_session, RoleName.DEPO_SORUMLUSU)},
    )

    assert response.status_code == 409
    assert response.json()["error"]["rule"] == "BR-17"
    db_session.refresh(me)
    assert me.role.role_name == "YONETICI"
    assert me.full_name == "Test Kullanıcı"  # nothing of the request was saved


def test_own_name_and_email_can_be_changed(yonetici_client: ApiClient):
    me = yonetici_client.user

    response = yonetici_client.patch(
        f"{USERS}/{me.user_id}",
        json={"full_name": "Mehmet Öztürk", "role_id": me.role_id},
    )

    assert response.status_code == 200
    assert response.json()["full_name"] == "Mehmet Öztürk"


# --- AT-BR-17 (user part) / FR-03: Yönetici only -------------------------------------------------


def endpoint_calls(user_id: int) -> list[tuple[str, str, dict | None]]:
    return [
        ("GET", "/api/v1/roles", None),
        ("GET", USERS, None),
        (
            "POST",
            USERS,
            {"full_name": "X Y", "email": "x@stets.local", "role_id": 1, "password": NEW_PASSWORD},
        ),
        ("PATCH", f"{USERS}/{user_id}", {"full_name": "X Y"}),
        ("PATCH", f"{USERS}/{user_id}/status", {"is_active": False}),
    ]


@pytest.mark.parametrize("role", [RoleName.DEPO_SORUMLUSU, RoleName.TEKNIK_PERSONEL])
def test_at_br_17_other_roles_get_403(
    role: RoleName, client_as: Callable[..., ApiClient], db_session: Session
):
    target = make_user(db_session, RoleName.TEKNIK_PERSONEL)
    api = client_as(role)

    for method, url, body in endpoint_calls(target.user_id):
        response = api.request(method, url, json=body)
        assert response.status_code == 403, (method, url)
        assert response.json()["error"]["code"] == "FORBIDDEN"

    assert db_session.get(User, target.user_id).is_active is True
    assert audit_rows(db_session, target.user_id) == []


def test_anonymous_gets_401(client: ApiClient, db_session: Session):
    target = make_user(db_session)

    for method, url, body in endpoint_calls(target.user_id):
        assert client.request(method, url, json=body).status_code == 401, (method, url)


def test_users_endpoints_are_yonetici_only_and_members_are_for_yonetici_and_teknik():
    from app.main import app
    from app.modules.users.router import router

    routes = router.routes
    endpoints = {(method, route.path) for route in routes for method in route.methods}
    yonetici = [frozenset({RoleName.YONETICI})]
    member_staff = [frozenset({RoleName.YONETICI, RoleName.TEKNIK_PERSONEL})]
    member = [frozenset({RoleName.UYE})]
    expected = {
        ("GET", "/roles"): yonetici,
        ("GET", "/users"): yonetici,
        ("POST", "/users"): yonetici,
        ("PATCH", "/users/{user_id}"): yonetici,
        ("PATCH", "/users/{user_id}/status"): yonetici,
        ("GET", "/members"): member_staff,
        ("POST", "/members"): member_staff,
        ("PATCH", "/members/{user_id}"): member_staff,
        ("GET", "/members/linkable-persons"): member_staff,
        ("POST", "/members/register"): [],  # public self-registration (P3-K1)
        # Member photo (#189): never for Depo.
        ("GET", "/me/photo"): member,
        ("POST", "/me/photo"): member,
        ("POST", "/me/photo/remove"): member,
        ("GET", "/members/{user_id}/photo"): member_staff,
        ("POST", "/members/{user_id}/photo"): member_staff,
        ("POST", "/members/{user_id}/photo/remove"): member_staff,
    }
    assert endpoints == set(expected)
    documented = app.openapi()["paths"]
    assert {(method, path) for method, path in endpoints} <= {
        (method.upper(), path.removeprefix("/api/v1"))
        for path, operations in documented.items()
        for method in operations
    }
    for route in routes:
        allowed = [
            dependency.call.allowed_roles
            for dependency in route.dependant.dependencies
            if hasattr(dependency.call, "allowed_roles")
        ]
        for method in route.methods:
            assert allowed == expected[method, route.path], (method, route.path)


# --- Validation and not found --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("override", "field"),
    [
        ({"password": "kisa123"}, "password"),
        ({"password": "ş" * 37}, "password"),  # 37 characters, 74 bytes > bcrypt's 72
        ({"email": "ayse.stets.local"}, "email"),
        ({"full_name": "   "}, "full_name"),
        ({"role_id": 999}, "role_id"),
        ({"is_active": False}, "is_active"),
    ],
)
def test_invalid_create_is_400(
    override: dict, field: str, yonetici_client: ApiClient, db_session: Session
):
    response = yonetici_client.post(USERS, json=new_user_body(db_session, **override))

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert field in error["details"]["fields"]


def test_password_of_exactly_8_characters_is_accepted(
    yonetici_client: ApiClient, db_session: Session
):
    response = yonetici_client.post(USERS, json=new_user_body(db_session, password="12345678"))

    assert response.status_code == 201


def test_password_cannot_be_changed_through_the_user_edit(
    yonetici_client: ApiClient, db_session: Session
):
    target = make_user(db_session)

    response = yonetici_client.patch(f"{USERS}/{target.user_id}", json={"password": NEW_PASSWORD})

    assert response.status_code == 400
    assert "password" in response.json()["error"]["details"]["fields"]


def test_unknown_user_is_404(yonetici_client: ApiClient):
    for url, body in (
        (f"{USERS}/999999", {"full_name": "A B"}),
        (f"{USERS}/999999/status", {"is_active": True}),
    ):
        response = yonetici_client.patch(url, json=body)
        assert response.status_code == 404
        assert response.json()["error"]["message"] == "Kullanıcı bulunamadı."


def test_unknown_role_on_edit_is_400(yonetici_client: ApiClient, db_session: Session):
    target = make_user(db_session, RoleName.DEPO_SORUMLUSU)

    response = yonetici_client.patch(f"{USERS}/{target.user_id}", json={"role_id": 999})

    assert response.status_code == 400
    assert "role_id" in response.json()["error"]["details"]["fields"]


def test_member_role_cannot_be_given_from_the_staff_screen(
    yonetici_client: ApiClient, db_session: Session
):
    """P3-F0: member accounts come only from the member flow (P3-K1)."""
    uye = role_id(db_session, RoleName.UYE)
    target = make_user(db_session, RoleName.DEPO_SORUMLUSU)

    created = yonetici_client.post(USERS, json=new_user_body(db_session, role_id=uye))
    changed = yonetici_client.patch(f"{USERS}/{target.user_id}", json={"role_id": uye})

    for response in (created, changed):
        assert response.status_code == 400
        fields = response.json()["error"]["details"]["fields"]
        assert fields["role_id"] == "Üye hesapları bu ekrandan açılamaz."
    db_session.refresh(target)
    assert target.role.role_name == RoleName.DEPO_SORUMLUSU


# --- Lists ---------------------------------------------------------------------------------------


def test_roles_lists_the_three_staff_roles(yonetici_client: ApiClient):
    response = yonetici_client.get("/api/v1/roles")

    assert response.status_code == 200
    assert [role["role_name"] for role in response.json()] == [
        "YONETICI",
        "DEPO_SORUMLUSU",
        "TEKNIK_PERSONEL",
    ]
    assert all(set(role) == {"role_id", "role_name", "description"} for role in response.json())


def test_list_is_paged_and_sorted_by_name(yonetici_client: ApiClient, db_session: Session):
    for name in ("Zeynep Arslan", "Ahmet Demir", "Mehmet Öztürk"):
        make_user(db_session, RoleName.DEPO_SORUMLUSU, full_name=name)

    response = yonetici_client.get(USERS, params={"page_size": 2})

    assert response.status_code == 200
    body = response.json()
    assert (body["total"], body["page"], body["page_size"]) == (4, 1, 2)
    assert [user["full_name"] for user in body["items"]] == ["Ahmet Demir", "Mehmet Öztürk"]
    assert all("password_hash" not in user for user in body["items"])


def test_list_filters_by_role_and_status(yonetici_client: ApiClient, db_session: Session):
    depo = make_user(db_session, RoleName.DEPO_SORUMLUSU)
    make_user(db_session, RoleName.DEPO_SORUMLUSU, is_active=False)
    make_user(db_session, RoleName.TEKNIK_PERSONEL)

    response = yonetici_client.get(USERS, params={"role": "DEPO_SORUMLUSU", "is_active": "true"})

    assert [user["user_id"] for user in response.json()["items"]] == [depo.user_id]


def test_search_follows_turkish_case_rules(yonetici_client: ApiClient, db_session: Session):
    """D-27: `ı`↔`I` and `i`↔`İ` match each other; `i` and `I` do not."""
    isik = make_user(db_session, full_name="IŞIK Yıldız")
    ilker = make_user(db_session, full_name="İlker Çelik")

    def found(term: str) -> set[int]:
        items = yonetici_client.get(USERS, params={"q": term}).json()["items"]
        return {user["user_id"] for user in items}

    assert found("ışık") == {isik.user_id}
    assert found("ilker") == {ilker.user_id}
    assert isik.user_id not in found("isik")


def test_search_finds_email_regardless_of_case(yonetici_client: ApiClient, db_session: Session):
    """E-mail is the D-27 exception: ASCII `I` must find `i` (the collation pairs `I` with `ı`)."""
    target = make_user(db_session, full_name="Ahmet Demir", email="ilknur.kaya@stets.local")

    items = yonetici_client.get(USERS, params={"q": "ILKNUR.KAYA"}).json()["items"]

    assert [user["user_id"] for user in items] == [target.user_id]


def test_search_treats_wildcards_as_text(yonetici_client: ApiClient, db_session: Session):
    make_user(db_session, full_name="Ali Veli")

    assert yonetici_client.get(USERS, params={"q": "%"}).json()["total"] == 0


def test_unknown_sort_field_is_400(yonetici_client: ApiClient):
    response = yonetici_client.get(USERS, params={"sort": "password_hash"})

    assert response.status_code == 400
    assert "sort" in response.json()["error"]["details"]["fields"]


# --- Staff phone (P3-H2, #122) -------------------------------------------------------------------


def test_staff_phone_is_required_validated_and_can_be_changed(
    yonetici_client: ApiClient, db_session: Session
):
    without = new_user_body(db_session)
    del without["phone"]
    for body in (without, new_user_body(db_session, phone="12345")):
        response = yonetici_client.post(USERS, json=body)
        assert response.status_code == 400
        assert "phone" in response.json()["error"]["details"]["fields"]

    created = yonetici_client.post(USERS, json=new_user_body(db_session)).json()
    changed = yonetici_client.patch(
        f"{USERS}/{created['user_id']}", json={"phone": "+49 151 23456789"}
    )

    assert (created["phone"], changed.json()["phone"]) == ("0532 111 22 33", "+4915123456789")
    [row] = audit_rows(db_session, created["user_id"], "USER_UPDATED")
    assert row.details == {"phone": {"old": "0532 111 22 33", "new": "+4915123456789"}}


def test_a_member_phone_is_not_changed_from_the_staff_screen(
    yonetici_client: ApiClient, db_session: Session
):
    member = make_user(db_session, RoleName.UYE, phone="0532 111 22 33")

    response = yonetici_client.patch(f"{USERS}/{member.user_id}", json={"phone": "0533 111 22 33"})

    assert response.status_code == 400
    assert member.phone == "0532 111 22 33"
