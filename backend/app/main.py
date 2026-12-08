"""STETS backend entry point.

Creates the single FastAPI application. Module routers are registered here
(Milestone 1, M1-KUS-07); modules never edit this file.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings

API_PREFIX = "/api/v1"


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="STETS API",
        description="Spor Tesisi ve Ekipman Takip Sistemi — REST API",
        version="0.1.0",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH"],
        allow_headers=["Content-Type"],
    )

    @app.get(
        f"{API_PREFIX}/health",
        tags=["Sistem"],
        summary="Sistem durumu",
        description="API sürecinin çalıştığını doğrular. Oturum gerektirmez.",
    )
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
