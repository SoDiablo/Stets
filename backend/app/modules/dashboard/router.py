"""Dashboard (summary cards and charts) — API router.

Owner: Kusai (SoDiablo). Filled by: M2-KUS-05 (framework), M3-KUS-02 (real data).

Paths: /dashboard/summary, /dashboard/charts (api-contracts §3, §3.1).
Registered in app/main.py — do not edit main.py; add endpoints only in this file.
Every endpoint declares require_roles(...) or current_user (system-architecture §5).
"""

from fastapi import APIRouter

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])
