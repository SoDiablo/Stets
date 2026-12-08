"""STETS backend entry point.

Creates the single FastAPI application. Module routers and scheduled jobs are registered here
(M1-KUS-07); modules never edit this file.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core import scheduler
from app.core.audit import ClientIpMiddleware
from app.core.config import get_settings
from app.core.errors import register_exception_handlers

API_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # The scheduler (Sistem / Zamanlayıcı) runs in this process; not during automated tests.
    running = scheduler.start_scheduler() if get_settings().app_env != "test" else None
    app.state.scheduler = running
    try:
        yield
    finally:
        if running is not None:
            running.shutdown(wait=False)


def create_app() -> FastAPI:
    settings = get_settings()

    app = FastAPI(
        title="STETS API",
        description="Spor Tesisi ve Ekipman Takip Sistemi — REST API",
        version="0.1.0",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    register_exception_handlers(app)
    app.add_middleware(ClientIpMiddleware)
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
