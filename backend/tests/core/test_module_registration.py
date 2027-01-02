"""Every module router is mounted and every jobs module reaches the scheduler (M1-KUS-07).

Modules are discovered from the files on disk, so a new `router.py` or `jobs.py` that is not
registered in app/main.py fails this test.
"""

import importlib
import pkgutil
from types import ModuleType

import pytest
from fastapi import APIRouter

import app.modules
from app import main
from app.core import scheduler

EXPECTED_ROUTER_MODULES = {
    "app.modules.auth.router",
    "app.modules.users.router",
    "app.modules.inventory.router",
    "app.modules.notifications.router",
    "app.modules.access.router",
    "app.modules.member_panel.router",
    "app.modules.privacy.router",
    "app.modules.deletion.router",
    "app.modules.assignments.router",
    "app.modules.facilities.facilities.router",
    "app.modules.facilities.maintenance.router",
    "app.modules.facilities.faults.router",
    "app.modules.dashboard.router",
    "app.modules.reports.router",
    "app.modules.audit.router",
    "app.modules.reservations.router",
    "app.modules.subscriptions.router",
    "app.modules.subscriptions.payments.router",
    "app.modules.subscriptions.renewals.router",
    "app.modules.subscriptions.plans.router",
    "app.modules.subscriptions.management.router",
}
EXPECTED_JOB_MODULES = {
    "app.modules.access.jobs",
    "app.modules.assignments.jobs",
    "app.modules.facilities.jobs",
    "app.modules.subscriptions.jobs",
}


def discover(file_stem: str) -> dict[str, ModuleType]:
    found = {}
    for info in pkgutil.walk_packages(app.modules.__path__, prefix="app.modules."):
        if info.name.rsplit(".", 1)[-1] == file_stem:
            found[info.name] = importlib.import_module(info.name)
    return found


def mounted_routers(application) -> list[APIRouter]:
    # FastAPI 0.165 keeps an included router as one entry that points to the original router.
    return [
        route.original_router for route in application.routes if hasattr(route, "original_router")
    ]


def test_the_expected_modules_exist():
    assert set(discover("router")) == EXPECTED_ROUTER_MODULES
    assert set(discover("jobs")) == EXPECTED_JOB_MODULES


@pytest.mark.parametrize("module_name", sorted(EXPECTED_ROUTER_MODULES))
def test_every_module_router_is_mounted(module_name: str):
    router = importlib.import_module(module_name).router

    assert any(router is listed for listed in main.MODULE_ROUTERS), "missing in MODULE_ROUTERS"
    assert any(router is mounted for mounted in mounted_routers(main.app)), "not mounted in the app"
    assert router.tags, "router needs a Turkish tag for the API docs"


def test_module_routes_live_under_api_v1():
    paths = main.app.openapi()["paths"]

    assert paths  # at least /health and /auth/*
    assert all(path.startswith("/api/v1/") for path in paths)


@pytest.mark.parametrize("module_name", sorted(EXPECTED_JOB_MODULES))
def test_every_jobs_module_is_registered_with_the_scheduler(module_name: str):
    register_jobs = importlib.import_module(module_name).register_jobs
    scheduler.clear_registrations()

    main.create_app()

    assert register_jobs in scheduler.registered()


def test_the_scheduler_starts_with_every_module_registered():
    scheduler.clear_registrations()
    main.create_app()

    running = scheduler.start_scheduler()
    try:
        assert running.running
        job_ids = {job.id for job in running.get_jobs()}
        assert "assignments.mark_overdue" in job_ids
        assert "facilities.check_maintenance_due" in job_ids
        assert {
            "access.close_open_entries",
            "access.finish_reservations",
            "access.finish_reservations.quarterly",
        } <= job_ids
        assert {"subscriptions.close_expired", "subscriptions.notify_expiring"} <= job_ids
    finally:
        running.shutdown(wait=False)
        scheduler.clear_registrations()
