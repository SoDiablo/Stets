"""Smoke tests for the application skeleton (M1-KUS-01)."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings
from app.main import app

client = TestClient(app)


def test_health_returns_ok():
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_openapi_and_docs_are_served_under_api():
    openapi = client.get("/api/openapi.json")
    docs = client.get("/api/docs")

    assert openapi.status_code == 200
    assert docs.status_code == 200
    assert openapi.json()["paths"]["/api/v1/health"]["get"]["summary"] == "Sistem durumu"


def test_no_route_accepts_delete():
    # BR-15 / BR-16: the API exposes no DELETE endpoints at all.
    methods = {method for route in app.routes for method in getattr(route, "methods", set())}

    assert "DELETE" not in methods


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
