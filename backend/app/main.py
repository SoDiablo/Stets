"""STETS backend entry point.

Creates the single FastAPI application. Module routers and scheduled jobs are registered here
(M1-KUS-07); modules never edit this file.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# Loads every table model. Without it a row whose foreign key points to a table of a module that
# nothing else imports cannot be saved (bug #42: assignments -> equipment).
from app import models  # noqa: F401
from app.core import scheduler
from app.core.audit import ClientIpMiddleware
from app.core.config import get_settings
from app.core.errors import register_exception_handlers
from app.core.logging_config import configure_logging
from app.core.security import SessionRefreshMiddleware
from app.modules.assignments import jobs as assignment_jobs
from app.modules.assignments.router import router as assignments_router
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.facilities import jobs as facility_jobs
from app.modules.facilities.facilities.router import router as facilities_router
from app.modules.facilities.faults.router import router as faults_router
from app.modules.facilities.maintenance.router import router as maintenance_router
from app.modules.inventory.router import router as inventory_router
from app.modules.reports.router import router as reports_router
from app.modules.users.router import router as users_router

API_PREFIX = "/api/v1"

# Every module router, mounted under /api/v1 (M1-KUS-07). Members add endpoints in their own
# router.py; this list never changes for that. A test checks that no module router is missing.
MODULE_ROUTERS = (
    auth_router,
    users_router,  # Kusai — /roles, /users (M2-KUS-01)
    inventory_router,  # Lina
    assignments_router,  # Hussam
    facilities_router,  # Hilana
    maintenance_router,  # Hilana
    faults_router,  # Hilana
    dashboard_router,  # Kusai
    reports_router,  # Kusai
    audit_router,  # Hussam — FR-42
)

# Every module with scheduled jobs (architecture §4.7). Their register_jobs() adds the jobs.
JOB_REGISTRATIONS = (
    assignment_jobs.register_jobs,  # Hussam — mark_overdue (M2-HUS-04)
    facility_jobs.register_jobs,  # Hilana — check_maintenance_due (M2-HIL-04)
)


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
    configure_logging()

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
    app.add_middleware(SessionRefreshMiddleware)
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

    for router in MODULE_ROUTERS:
        app.include_router(router, prefix=API_PREFIX)

    # register() is idempotent; the jobs start with the scheduler in lifespan().
    for register_jobs in JOB_REGISTRATIONS:
        scheduler.register(register_jobs)

    return app


app = create_app()
