"""STETS backend entry point.

Creates the single FastAPI application. Module routers and scheduled jobs are registered here
(M1-KUS-07); modules never edit this file.
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

# Loads every table model. Without it a row whose foreign key points to a table of a module that
# nothing else imports cannot be saved (bug #42: assignments -> equipment).
from app import models  # noqa: F401
from app.core import scheduler
from app.core.audit import ClientIpMiddleware
from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import register_exception_handlers
from app.core.logging_config import configure_logging
from app.core.security import SessionRefreshMiddleware
from app.modules.access import jobs as access_jobs
from app.modules.access.router import router as access_router
from app.modules.assignments import jobs as assignment_jobs
from app.modules.assignments.router import router as assignments_router
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.deletion.router import router as deletion_router
from app.modules.facilities import jobs as facility_jobs
from app.modules.facilities.facilities.router import router as facilities_router
from app.modules.facilities.faults import service as faults_service
from app.modules.facilities.faults.router import router as faults_router
from app.modules.facilities.maintenance.router import router as maintenance_router
from app.modules.inventory.router import router as inventory_router
from app.modules.member_panel.router import router as member_panel_router
from app.modules.notifications.router import router as notifications_router
from app.modules.privacy.router import router as privacy_router
from app.modules.reports.router import router as reports_router
from app.modules.reservations import fixed_slots, room_faults
from app.modules.reservations import service as reservations_service
from app.modules.reservations.router import router as reservations_router
from app.modules.subscriptions import jobs as subscription_jobs
from app.modules.subscriptions.management import history as subscription_history
from app.modules.subscriptions.management.router import router as subscription_management_router
from app.modules.subscriptions.payments.router import router as subscription_payments_router
from app.modules.subscriptions.plans.router import router as subscription_plans_router
from app.modules.subscriptions.renewals import service as subscription_renewals
from app.modules.subscriptions.renewals.router import router as subscription_renewals_router
from app.modules.subscriptions.router import router as subscriptions_router
from app.modules.users.router import router as users_router

API_PREFIX = "/api/v1"
APP_VERSION = "0.1.0"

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
    notifications_router,  # Kusai — P3-K3
    access_router,  # Kusai — P3-K4
    member_panel_router,  # Kusai — P3-K2
    reservations_router,  # Hussam - P3-H1
    subscriptions_router,  # Lina - P3-L1
    subscription_payments_router,  # Lina — P3-L2
    subscription_renewals_router,  # Lina - P3-L3
    subscription_plans_router,  # Kusai - #175
    subscription_management_router,  # Kusai - #175
    privacy_router,  # Kusai - #178
    deletion_router,  # Kusai - #178
)

# Every module with scheduled jobs (architecture §4.7). Their register_jobs() adds the jobs.
JOB_REGISTRATIONS = (
    assignment_jobs.register_jobs,  # Hussam — mark_overdue (M2-HUS-04)
    facility_jobs.register_jobs,  # Hilana — check_maintenance_due (M2-HIL-04)
    access_jobs.register_jobs,  # Hussam — finish_reservations (P3-H4)
    subscription_jobs.register_jobs,  # Lina — renewal notice, closing (P3-L3)
)

# P3-Hi4 (#133): facilities may not import reservations, so the reservations side that notifies or
# postpones after a Büyük changing-room fault is registered here (runs in the report's transaction).
faults_service.register_closed_room_handler(room_faults.handle_closed_room)
# P3-L3 (#127): subscriptions may not import reservations either; a closing fixed-hour
# subscription releases its reservations through this (runs in the closing job's transaction).
subscription_jobs.register_fixed_slot_release(reservations_service.release_reservations)
# ... and a renewed one books its next period through this (runs in the renewal's transaction).
subscription_renewals.register_fixed_period_booking(fixed_slots.book_period)
# ... and its history names the reservations that used an hour through this (#175).
subscription_history.register_reservation_names(reservations_service.reservation_names)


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


logger = logging.getLogger(__name__)

# The browser asks for these again every time, so a new deploy is seen at once (P3-K6). The files
# under /assets have a hash in their name and need no rule.
NO_CACHE = {"Cache-Control": "no-cache"}
PWA_MEDIA_TYPES = {
    "sw.js": "text/javascript",
    "manifest.webmanifest": "application/manifest+json",
}


def mount_frontend(app: FastAPI, dist_path: Path) -> None:
    """Serve the built React app from the API, so the whole app lives on one URL.

    Only used when APP_SERVE_FRONTEND is on (the online demo). In local development the frontend
    runs on the Vite dev server and this does nothing.

    - `/assets/...` and the other files of the build are served as static files.
    - Every other path returns index.html, so a page reload on a client-side route (/zimmet, ...)
      works (SPA fallback).
    - `/api/...` is never touched: the API routes keep priority and an unknown /api path still
      answers 404 with the usual JSON error body.
    """
    if not dist_path.is_dir():
        raise RuntimeError(
            f"the frontend build is missing: {dist_path} does not exist. "
            "Build it (npm run build in frontend/) or point APP_FRONTEND_DIST to it."
        )

    index_file = dist_path / "index.html"
    assets_dir = dist_path / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str) -> FileResponse:
        # The API keeps priority: an unknown /api path must answer with the JSON 404, not HTML.
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(status_code=404, detail="Not Found")
        # A real file in the build (favicon, manifest, ...) is served as it is.
        candidate = (dist_path / full_path).resolve()
        if candidate.is_file() and candidate.is_relative_to(dist_path.resolve()):
            # The type is given, not guessed: the guess depends on the machine (Windows registry).
            media_type = PWA_MEDIA_TYPES.get(candidate.name)
            headers = NO_CACHE if media_type or candidate == index_file.resolve() else None
            return FileResponse(candidate, media_type=media_type, headers=headers)
        return FileResponse(index_file, headers=NO_CACHE)


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    database: bool
    scheduler: bool


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()

    app = FastAPI(
        title="STETS API",
        description="Spor Tesisi ve Ekipman Takip Sistemi — REST API",
        version=APP_VERSION,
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
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
    )

    @app.get("/api/health", include_in_schema=False)
    @app.get(
        f"{API_PREFIX}/health",
        tags=["Sistem"],
        summary="Sistem durumu",
        description=(
            "Sürüm, veritabanı ve zamanlayıcı durumu. Oturum gerektirmez, gizli bilgi içermez. "
            "API süreci çalıştıkça 200 döner; bir parça çalışmıyorsa `status` `degraded` olur."
        ),
    )
    def health(session: Session = Depends(get_db)) -> Health:
        try:
            session.execute(text("SELECT 1"))
            database = True
        except SQLAlchemyError:
            logger.exception("Health check: the database cannot be reached")
            database = False
        running = getattr(app.state, "scheduler", None)
        scheduler_on = running is not None and running.running
        return Health(
            status="ok" if database and scheduler_on else "degraded",
            version=APP_VERSION,
            database=database,
            scheduler=scheduler_on,
        )

    for router in MODULE_ROUTERS:
        app.include_router(router, prefix=API_PREFIX)

    # register() is idempotent; the jobs start with the scheduler in lifespan().
    for register_jobs in JOB_REGISTRATIONS:
        scheduler.register(register_jobs)

    # The online demo serves the built frontend from this process (one URL, same-origin cookie).
    # Off by default: local development uses the Vite dev server.
    if settings.app_serve_frontend:
        mount_frontend(app, Path(settings.app_frontend_dist))

    return app


app = create_app()
