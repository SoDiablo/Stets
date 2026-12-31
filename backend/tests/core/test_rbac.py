"""require_roles (FR-03 base) and the session-refresh middleware on a small test app (M1-KUS-04)."""

from collections.abc import Iterator

import pytest
from fastapi import Depends, FastAPI, Response
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.errors import BusinessRuleError, register_exception_handlers
from app.core.models import RoleName, User
from app.core.rbac import ALL_ROLES, require_roles
from app.core.security import (
    SESSION_COOKIE,
    SessionRefreshMiddleware,
    create_session_token,
    current_user,
)
from tests.factories import make_user

Y, D, T = RoleName.YONETICI, RoleName.DEPO_SORUMLUSU, RoleName.TEKNIK_PERSONEL

rbac_app = FastAPI()
register_exception_handlers(rbac_app)
rbac_app.add_middleware(SessionRefreshMiddleware)


@rbac_app.get("/only-manager")
def only_manager(user: User = Depends(require_roles(Y))) -> dict[str, int]:
    return {"user_id": user.user_id}


@rbac_app.get("/warehouse-or-manager")
def warehouse_or_manager(user: User = Depends(require_roles(D, Y))) -> dict[str, str]:
    return {"role": user.role.role_name}


@rbac_app.post("/rule-violation")
def rule_violation(_user: User = Depends(current_user)) -> None:
    raise BusinessRuleError("BR-04", "Zimmet miktarı kullanılabilir stoktan fazla olamaz.")


@rbac_app.get("/download")
def download(_user: User = Depends(current_user)) -> Response:
    return Response(b"a;b", media_type="text/csv")


@pytest.fixture
def rbac_client(db_session: Session) -> Iterator[TestClient]:
    rbac_app.dependency_overrides[get_db] = lambda: db_session
    try:
        yield TestClient(rbac_app, base_url="https://testserver")
    finally:
        rbac_app.dependency_overrides.clear()


def as_user(client: TestClient, user: User) -> TestClient:
    client.cookies.set(SESSION_COOKIE, create_session_token(user.user_id, user.role.role_name))
    return client


def session_cookies(response) -> list[str]:
    return [h for h in response.headers.get_list("set-cookie") if h.startswith("stets_session=")]


@pytest.mark.parametrize(
    ("role", "path", "expected"),
    [
        (Y, "/only-manager", 200),
        (D, "/only-manager", 403),
        (T, "/only-manager", 403),
        (Y, "/warehouse-or-manager", 200),
        (D, "/warehouse-or-manager", 200),
        (T, "/warehouse-or-manager", 403),
    ],
)
def test_roles_are_enforced(
    rbac_client: TestClient, db_session: Session, role: RoleName, path: str, expected: int
):
    client = as_user(rbac_client, make_user(db_session, role))

    assert client.get(path).status_code == expected


def test_forbidden_body_follows_the_contract(rbac_client: TestClient, db_session: Session):
    response = as_user(rbac_client, make_user(db_session, T)).get("/only-manager")

    assert response.json() == {
        "error": {"code": "FORBIDDEN", "message": "Bu işlem için yetkiniz yok."}
    }


def test_no_session_is_401_before_any_role_check(rbac_client: TestClient):
    response = rbac_client.get("/only-manager")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_role_comes_from_the_database_not_from_the_token(
    rbac_client: TestClient, db_session: Session
):
    # A token claiming YONETICI does not help a Teknik Personel user.
    user = make_user(db_session, T)
    rbac_client.cookies.set(SESSION_COOKIE, create_session_token(user.user_id, "YONETICI"))

    assert rbac_client.get("/only-manager").status_code == 403


def test_require_roles_needs_valid_roles():
    with pytest.raises(ValueError, match="at least one role"):
        require_roles()
    with pytest.raises(ValueError):
        require_roles("ADMIN")  # type: ignore[arg-type]


def test_allowed_roles_are_inspectable_for_the_matrix_test():
    assert require_roles(D, Y).allowed_roles == {D, Y}
    assert set(ALL_ROLES) == {Y, D, T, RoleName.UYE}


# --- Sliding refresh reaches every kind of response ------------------------------------------


def test_refresh_also_on_business_rule_errors(rbac_client: TestClient, db_session: Session):
    response = as_user(rbac_client, make_user(db_session, D)).post("/rule-violation")

    assert response.status_code == 409
    assert len(session_cookies(response)) == 1


def test_refresh_also_on_responses_returned_directly(rbac_client: TestClient, db_session: Session):
    response = as_user(rbac_client, make_user(db_session, D)).get("/download")

    assert response.status_code == 200
    assert response.text == "a;b"
    assert len(session_cookies(response)) == 1


def test_refresh_also_on_403(rbac_client: TestClient, db_session: Session):
    # The user is still active (just not allowed here), so the session stays alive.
    response = as_user(rbac_client, make_user(db_session, T)).get("/only-manager")

    assert response.status_code == 403
    assert len(session_cookies(response)) == 1
