"""Maintenance (plans and records) — API router.

Owner: Hilana (hilananassar). Filled by: M2-HIL-02 (plans), M2-HIL-03 (records).

Paths: /maintenance-plans, /maintenance-records (api-contracts §6). This module serves several
resources, so the router has no common prefix: write the full path on each endpoint.
Registered in app/main.py — do not edit main.py; add endpoints only in this file.
Every endpoint declares require_roles(...) or current_user (system-architecture §5).
"""

from fastapi import APIRouter

router = APIRouter(tags=["Bakım & Onarım"])
