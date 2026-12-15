"""Application settings loaded from environment variables (and the repository-root `.env`).

Variable names follow the shared convention: APP_, DB_, JWT_, AUTH_, SMTP_, FRONTEND_ prefixes.
Secrets have no default value and must be provided by the environment; `.env.example`
lists every variable with placeholder values only.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_timezone: str = "Europe/Istanbul"
    app_cors_origins: str = "http://localhost:5173"

    db_host: str = "localhost"
    db_port: int = 3306
    db_name: str = "stets"
    db_user: str = "stets_app"
    db_password: SecretStr
    db_test_name: str = "stets_test"

    jwt_secret: SecretStr
    jwt_expire_minutes: int = 30

    auth_max_failed_attempts: int = 3
    auth_lock_minutes: int = 15

    smtp_host: str = "localhost"
    smtp_port: int = 1025
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from: str = "no-reply@stets.local"

    frontend_base_url: str = "http://localhost:5173"

    # Serve the built React app from the API (one container, one URL). Off by default: in local
    # development the frontend runs on the Vite dev server (port 5173) and talks to the API on
    # port 8000. The online demo turns it on so the session cookie is same-origin.
    app_serve_frontend: bool = False
    app_frontend_dist: str = "/app/static"

    # Password for the fictional demo users created by `python -m app.seed` (development only).
    app_demo_password: SecretStr | None = None

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.app_cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
