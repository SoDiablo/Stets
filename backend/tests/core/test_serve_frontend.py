"""The online demo serves the built React app from the API (one URL, same-origin session cookie).

Only APP_SERVE_FRONTEND turns this on; local development keeps using the Vite dev server.
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings, get_settings
from app.main import create_app

INDEX_HTML = (
    "<!doctype html><html><head><title>STETS</title></head>"
    "<body><div id='root'></div></body></html>"
)


@pytest.fixture
def dist_folder(tmp_path: Path) -> Path:
    """A folder that looks like the output of `npm run build`."""
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(INDEX_HTML, encoding="utf-8")
    (dist / "assets" / "index-abc123.js").write_text("console.log('stets')", encoding="utf-8")
    (dist / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    return dist


@pytest.fixture
def spa_client(dist_folder: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """A client of an app that serves the frontend from `dist_folder`.

    The settings come from the environment, exactly as they do on Railway; `create_app()` reads
    them through `get_settings()`.
    """
    monkeypatch.setenv("APP_SERVE_FRONTEND", "true")
    monkeypatch.setenv("APP_FRONTEND_DIST", str(dist_folder))
    # The settings are cached; the cache was filled when app.main was imported.
    get_settings.cache_clear()
    try:
        with TestClient(create_app()) as client:
            yield client
    finally:
        get_settings.cache_clear()


def test_index_is_served_at_the_root(spa_client: TestClient):
    response = spa_client.get("/")

    assert response.status_code == 200
    assert "text/html" in response.headers["content-type"]
    assert "<div id='root'></div>" in response.text


def test_client_side_route_falls_back_to_index(spa_client: TestClient):
    """A reload on /zimmet must return the app, not a 404 (SPA fallback)."""
    response = spa_client.get("/zimmet")

    assert response.status_code == 200
    assert "<div id='root'></div>" in response.text


def test_health_still_answers_json(spa_client: TestClient):
    """The API keeps priority: /api/v1/health is JSON, not the index page."""
    response = spa_client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json()["version"] == "0.1.0"


def test_unknown_api_path_answers_json_404(spa_client: TestClient):
    """An unknown /api path is a JSON 404, never the index page."""
    response = spa_client.get("/api/v1/bilinmeyen-uc-nokta")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_static_assets_are_served(spa_client: TestClient):
    response = spa_client.get("/assets/index-abc123.js")

    assert response.status_code == 200
    assert "stets" in response.text


def test_other_files_of_the_build_are_served(spa_client: TestClient):
    response = spa_client.get("/favicon.svg")

    assert response.status_code == 200
    assert response.text == "<svg/>"


def test_frontend_is_not_served_when_the_flag_is_off():
    """Default: the app does not serve the frontend, so the local setup does not change."""
    settings = Settings(_env_file=None, db_password="x", jwt_secret="y")

    assert settings.app_serve_frontend is False
    assert settings.app_frontend_dist == "/app/static"


def test_api_docs_are_still_served(spa_client: TestClient):
    """The catch-all route must not shadow the API documentation."""
    docs = spa_client.get("/api/docs")
    openapi = spa_client.get("/api/openapi.json")

    assert docs.status_code == 200
    assert openapi.status_code == 200


def test_a_missing_build_is_reported_clearly(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """A wrong APP_FRONTEND_DIST must fail with a message that says what to do."""
    monkeypatch.setenv("APP_SERVE_FRONTEND", "true")
    monkeypatch.setenv("APP_FRONTEND_DIST", str(tmp_path / "does-not-exist"))
    get_settings.cache_clear()
    try:
        with pytest.raises(RuntimeError, match="frontend build is missing"):
            create_app()
    finally:
        get_settings.cache_clear()


@pytest.mark.parametrize(
    ("name", "content_type"),
    [("sw.js", "text/javascript"), ("manifest.webmanifest", "application/manifest+json")],
)
def test_pwa_files_have_their_type_and_are_not_kept(
    spa_client: TestClient, dist_folder: Path, name: str, content_type: str
):
    (dist_folder / name).write_text("{}", encoding="utf-8")

    response = spa_client.get(f"/{name}")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(content_type)
    assert response.headers["cache-control"] == "no-cache"


@pytest.mark.parametrize("path", ["/", "/index.html", "/zimmet"])
def test_index_is_asked_again_after_a_deploy(spa_client: TestClient, path: str):
    assert spa_client.get(path).headers["cache-control"] == "no-cache"
