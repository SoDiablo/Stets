"""Smoke tests for the application skeleton (M1-KUS-01)."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.exc import OperationalError

from app.core.config import Settings
from app.core.database import get_db
from app.main import app
from tests.clients import ApiClient

anonymous = TestClient(app)


@pytest.mark.parametrize("path", ["/api/health", "/api/v1/health"])
def test_health_reports_every_part_without_a_login(client: ApiClient, path: str):
    response = client.get(path)

    assert response.status_code == 200
    # The scheduler does not run during tests.
    assert response.json() == {
        "status": "degraded",
        "version": "0.1.0",
        "database": True,
        "scheduler": False,
    }


def test_health_answers_when_the_database_is_down(client: ApiClient):
    class Down:
        def execute(self, _statement):
            raise OperationalError("SELECT 1", {}, Exception("secret-host refused"))

    app.dependency_overrides[get_db] = Down
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json()["database"] is False
    assert "secret-host" not in response.text


def test_openapi_and_docs_are_served_under_api():
    openapi = anonymous.get("/api/openapi.json")
    docs = anonymous.get("/api/docs")

    assert openapi.status_code == 200
    assert docs.status_code == 200
    assert openapi.json()["paths"]["/api/v1/health"]["get"]["summary"] == "Sistem durumu"


def test_settings_require_secrets(monkeypatch):
    monkeypatch.delenv("JWT_SECRET", raising=False)
    monkeypatch.delenv("DB_PASSWORD", raising=False)

    with pytest.raises(ValidationError) as exc_info:
        Settings(_env_file=None)

    missing = {error["loc"][0] for error in exc_info.value.errors()}
    assert missing == {"db_password", "jwt_secret"}


def test_cors_origins_are_split_on_commas():
    settings = Settings(
        _env_file=None,
        db_password="x",
        jwt_secret="y",
        app_cors_origins="http://localhost:5173, http://127.0.0.1:5173",
    )

    assert settings.cors_origins == ["http://localhost:5173", "http://127.0.0.1:5173"]
