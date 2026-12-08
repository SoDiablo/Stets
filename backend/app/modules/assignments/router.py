"""Assignments (persons, assignments, returns, exceptions) — API router.

Owner: Hussam (HUSSAM-ALSHARIF). Filled by: M2-HUS-01 (persons), M2-HUS-02 (assignment),
M2-HUS-03 (returns), M2-HUS-04 (overdue), M2-HUS-05 (exceptions), M2-HUS-06 (history).

Paths: /persons, /assignments (api-contracts §5). This module serves several
resources, so the router has no common prefix: write the full path on each endpoint.
Registered in app/main.py — do not edit main.py; add endpoints only in this file.
Every endpoint declares require_roles(...) or current_user (system-architecture §5).
"""

from fastapi import APIRouter

router = APIRouter(tags=["Zimmet / İade"])
