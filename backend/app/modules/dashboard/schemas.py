"""Dashboard (summary cards and open alerts) - response schemas (Pydantic).

Owner: Kusai (SoDiablo). K1 / M2-KUS-05 (framework), M3-KUS-02 (real data).

Field names follow api-contracts §3.1, plus `overdue_maintenance` (added by Kusai 2026-12-10).
A count is `null` while its provider's stats() is not merged yet; the screen shows
"Veri hazırlanıyor" instead of a made-up number.
"""

from pydantic import BaseModel

from app.core.models import AlertType
from app.core.time import UtcDateTime


class RecentAlert(BaseModel):
    alert_id: int
    alert_type: AlertType
    message: str
    entity_type: str
    entity_id: int | None
    is_read: bool
    created_at: UtcDateTime


class RoleCounts(BaseModel):
    """Proje 3 counts (P3-K5). A count the role may not see is left out of the response."""

    todays_reservations: int | None = None
    inside_now: int | None = None
    payment_pending: int | None = None
    postponed_reservations: int | None = None
    pending_equipment_requests: int | None = None


class DashboardSummary(BaseModel):
    total_products: int | None
    total_quantity: int | None
    low_stock_products: int | None
    active_assignments: int | None
    overdue_assignments: int | None
    open_faults: int | None
    upcoming_maintenance: int | None
    overdue_maintenance: int | None
    role_counts: RoleCounts
    recent_alerts: list[RecentAlert]
