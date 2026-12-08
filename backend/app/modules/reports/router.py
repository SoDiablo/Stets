"""Reports (preview and PDF/Excel export) — API router.

Owner: Kusai (SoDiablo). Filled by: M2-KUS-06 (framework, export), M3-KUS-03 (real data).

Paths: /reports/{report_type}, /reports/{report_type}/export (api-contracts §3, §3.2).
Registered in app/main.py — do not edit main.py; add endpoints only in this file.
Every endpoint declares require_roles(...) or current_user (system-architecture §5).
"""

from fastapi import APIRouter

router = APIRouter(prefix="/reports", tags=["Raporlar"])
