"""API test clients (owner: Kusai). Use the fixtures in conftest.py; import `ApiClient` for types:

from tests.clients import ApiClient

def test_list(depo_client: ApiClient): ...
"""

from fastapi.testclient import TestClient

from app.core.models import User
from app.core.security import SESSION_COOKIE, create_session_token
from app.main import app


class ApiClient(TestClient):
    """TestClient with the logged-in `user` (None for the anonymous `client`)."""

    user: User | None = None


def new_client(user: User | None = None) -> ApiClient:
    """Client for the app; logged in as `user` when given (session cookie, no password check)."""
    # https:// so the Secure session cookie is sent back like a browser would (D-11).
    api = ApiClient(app, base_url="https://testserver")
    if user is not None:
        api.user = user
        token = create_session_token(user.user_id, user.role.role_name, user.session_version)
        api.cookies.set(SESSION_COOKIE, token)
    return api
