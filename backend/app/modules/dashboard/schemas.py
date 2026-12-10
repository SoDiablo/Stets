"""Dashboard (summary cards and open alerts) - response schemas (Pydantic).

Owner: Kusai (SoDiablo). K1 / M2-KUS-05 (framework), M3-KUS-02 (real data).

Field names follow api-contracts §3.1, plus `overdue_maintenance` (added by Kusai 2026-12-10).
A count is `null` while its provider's stats() is not merged yet; the screen shows
"Veri hazırlanıyor" instead of a made-up number.
"""

from pydantic import BaseModel, ConfigDict

from app.core.models import AlertType
from app.core.time import UtcDateTime


class RecentAlert(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    alert_id: int
    alert_type: AlertType
    message: str
    created_at: UtcDateTime


class DashboardSummary(BaseModel):
    total_products: int | None
    total_quantity: int | None
    low_stock_products: int | None
    active_assignments: int | None
    overdue_assignments: int | None
    open_faults: int | None
    upcoming_maintenance: int | None
    overdue_maintenance: int | None
    recent_alerts: list[RecentAlert]
