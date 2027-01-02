"""P3-K1: a member (UYE) gets 403 on every endpoint except the few listed here.

The walk uses the OpenAPI document, so a new endpoint is checked without touching this file. An
endpoint meant for members must be added to MEMBER_ENDPOINTS — and must return only their own data.
"""

import re

import pytest

from app.core.models import RoleName
from app.core.rbac import STAFF_ROLES
from app.main import app
from tests.clients import ApiClient
from tests.factories import make_member

PUBLIC_ENDPOINTS = {
    ("GET", "/api/v1/health"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/members/register"),
    ("GET", "/api/v1/privacy/notice"),  # text version and who is responsible (#178)
}
MEMBER_ENDPOINTS = {
    ("GET", "/api/v1/auth/me"),
    ("POST", "/api/v1/auth/logout"),
    ("POST", "/api/v1/auth/password/change"),
    ("GET", "/api/v1/notifications"),
    ("PATCH", "/api/v1/notifications/read-all"),
    ("GET", "/api/v1/access/my-qr"),
    ("GET", "/api/v1/access/my-history"),  # own entries and exits
    ("POST", "/api/v1/access/scan"),
    ("GET", "/api/v1/me/reservations"),
    ("POST", "/api/v1/me/reservations/{reservation_id}/cancel"),
    ("GET", "/api/v1/me/subscriptions"),
    ("GET", "/api/v1/me/subscription-history"),  # own events, no notes or staff names (#175)
    # KVKK (#178): own data, own request, own confirmation.
    ("POST", "/api/v1/me/privacy-notice"),
    ("GET", "/api/v1/me/data"),
    ("GET", "/api/v1/me/photo"),  # own photo (#189)
    ("POST", "/api/v1/me/photo"),
    ("POST", "/api/v1/me/photo/remove"),
    ("GET", "/api/v1/me/data/export"),
    ("POST", "/api/v1/me/erasure-requests"),
    # Booking (P3-H1): free/taken hours without names; a member books only for themself.
    ("GET", "/api/v1/reservations/areas"),
    ("GET", "/api/v1/reservations/areas/{facility_id}/slots"),
    ("POST", "/api/v1/reservations"),
    ("GET", "/api/v1/reservations/areas/{facility_id}/equipment"),  # products and limits only
    ("PATCH", "/api/v1/notifications/{notification_id}/read"),
    # Renewal request (P3-L3): own subscription only; another member's gives 404.
    ("POST", "/api/v1/subscriptions/{subscription_id}/renewal"),
}
ALL_ENDPOINTS = {
    (method.upper(), path) for path, methods in app.openapi()["paths"].items() for method in methods
}
STAFF_ENDPOINTS = sorted(ALL_ENDPOINTS - PUBLIC_ENDPOINTS - MEMBER_ENDPOINTS)


def call(client: ApiClient, method: str, path: str):
    return client.request(method, re.sub(r"\{[^}]+\}", "1", path))


def test_the_lists_name_real_endpoints():
    assert ALL_ENDPOINTS >= PUBLIC_ENDPOINTS | MEMBER_ENDPOINTS
    assert len(STAFF_ENDPOINTS) > 40


@pytest.mark.parametrize(("method", "path"), STAFF_ENDPOINTS)
def test_member_gets_403_on_every_staff_endpoint(client_as, db_session, method: str, path: str):
    member = client_as(user=make_member(db_session))

    response = call(member, method, path)

    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "FORBIDDEN"


@pytest.mark.parametrize(("method", "path"), STAFF_ENDPOINTS + sorted(MEMBER_ENDPOINTS))
def test_no_endpoint_is_open_without_a_session(client: ApiClient, method: str, path: str):
    assert call(client, method, path).status_code == 401


def test_member_sees_only_their_own_identity(client_as, db_session):
    make_member(db_session, full_name="Başka Üye")
    member = client_as(user=make_member(db_session, full_name="Elif Üye"))

    body = member.get("/api/v1/auth/me").json()

    assert (body["full_name"], body["role"]["role_name"]) == ("Elif Üye", "UYE")


def test_staff_roles_are_every_role_but_the_member():
    assert {*STAFF_ROLES, RoleName.UYE} == set(RoleName)
