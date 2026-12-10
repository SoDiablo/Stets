"""Dashboard (summary cards and open alerts) - service layer (FR-38, F6).

Owner: Kusai (SoDiablo). K1 / M2-KUS-05; real-data check in K2.

The numbers come from each module's provider functions (integration-map §2-§3, signatures
exactly as there):

- Lina, app/modules/inventory/service.py:
  stats(session) -> {total_products, warehouse_and_faulty_qty, low_stock_products}
- Hussam, app/modules/assignments/service.py:
  stats(session) -> {active_assignments, overdue_assignments}
  get_assigned_qty_by_equipment(session, equipment_ids=None) -> dict[int, int]
- Hilana, app/modules/facilities/stats.py:
  stats(session) -> {open_faults, upcoming_maintenance, overdue_maintenance}

A provider that is not merged yet is simply missing: its numbers are `None` and the screen says
"Veri hazırlanıyor". As soon as the owner's function is on `main` it is used — nothing here
changes. Tests replace the providers with stubs of the same signatures.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.alerts import VISIBLE_ALERT_TYPES
from app.core.models import RoleName, User
from app.modules.assignments import service as assignments_service
from app.modules.dashboard import repository
from app.modules.dashboard.schemas import DashboardSummary, RecentAlert
from app.modules.inventory import service as inventory_service

try:
    import app.modules.facilities.stats as facilities_stats
except ModuleNotFoundError as missing:  # not merged yet (F3 / Hilana)
    if missing.name != "app.modules.facilities.stats":
        raise  # the file exists but imports something broken: do not hide that
    facilities_stats = None

RECENT_ALERTS_LIMIT = 5

StatsProvider = Callable[[Session], Mapping[str, int]]
AssignedQtyProvider = Callable[..., Mapping[int, int]]


@dataclass(frozen=True)
class Providers:
    inventory_stats: StatsProvider | None
    assignments_stats: StatsProvider | None
    assigned_qty_by_equipment: AssignedQtyProvider | None
    facilities_stats: StatsProvider | None


def default_providers() -> Providers:
    """The providers' real functions, or None for those not merged yet (FastAPI dependency)."""
    return Providers(
        inventory_stats=getattr(inventory_service, "stats", None),
        assignments_stats=getattr(assignments_service, "stats", None),
        assigned_qty_by_equipment=getattr(
            assignments_service, "get_assigned_qty_by_equipment", None
        ),
        facilities_stats=getattr(facilities_stats, "stats", None),
    )


def _counts(provider: StatsProvider | None, session: Session, keys: tuple[str, ...]) -> dict:
    if provider is None:
        return dict.fromkeys(keys)
    result = provider(session)
    return {key: int(result[key]) for key in keys}


def summary(session: Session, user: User, providers: Providers) -> DashboardSummary:
    inventory = _counts(
        providers.inventory_stats,
        session,
        ("total_products", "warehouse_and_faulty_qty", "low_stock_products"),
    )
    assignments = _counts(
        providers.assignments_stats, session, ("active_assignments", "overdue_assignments")
    )
    facilities = _counts(
        providers.facilities_stats,
        session,
        ("open_faults", "upcoming_maintenance", "overdue_maintenance"),
    )

    # Quantity in the warehouse (usable + faulty) plus the quantity out on assignments
    # (D-15). Only shown when both parts are known; half a sum would be wrong.
    total_quantity = None
    if inventory["warehouse_and_faulty_qty"] is not None and providers.assigned_qty_by_equipment:
        assigned = providers.assigned_qty_by_equipment(session)
        total_quantity = inventory["warehouse_and_faulty_qty"] + sum(assigned.values())

    visible = VISIBLE_ALERT_TYPES[RoleName(user.role.role_name)]
    alerts = repository.open_alerts(session, visible, RECENT_ALERTS_LIMIT)

    return DashboardSummary(
        total_products=inventory["total_products"],
        total_quantity=total_quantity,
        low_stock_products=inventory["low_stock_products"],
        **assignments,
        **facilities,
        recent_alerts=[RecentAlert.model_validate(alert) for alert in alerts],
    )
