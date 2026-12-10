"""Dashboard (summary cards and open alerts) — API router.

Owner: Kusai (SoDiablo). K1 / M2-KUS-05 (framework), M3-KUS-02 (real data).

Paths: /dashboard/summary (api-contracts §3, §3.1). /dashboard/charts is postponed (MVP).
Registered in app/main.py — do not edit main.py; add endpoints only in this file.
Every endpoint declares require_roles(...) or current_user (system-architecture §5).
"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import User
from app.core.security import current_user
from app.modules.dashboard import service
from app.modules.dashboard.schemas import DashboardSummary

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


@router.get(
    "/summary",
    response_model=DashboardSummary,
    summary="Genel bakış göstergeleri",
    description=(
        "Toplam ürün, düşük stok, aktif zimmet, gecikmiş iade, açık arıza, yaklaşan ve gecikmiş "
        "bakım sayıları ile rolünüze ait son açık bildirimler (FR-38). Henüz hazır olmayan bir "
        "modülün sayıları `null` döner."
    ),
    responses={401: {}},
)
def get_summary(
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
    providers: service.Providers = Depends(service.default_providers),
) -> DashboardSummary:
    return service.summary(session, user, providers)
