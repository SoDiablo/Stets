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

- Proje 3 (P3-K5), one function per count, in ROLE_COUNTS: reservations/stats.py,
  subscriptions/stats.py and access/stats.py. They return None until their owner fills them. A
  count is only computed and sent for the roles listed with it.

A provider that is not merged yet is simply missing: its numbers are `None` and the screen says
"Veri hazırlanıyor". As soon as the owner's function is on `main` it is used — nothing here
changes. Tests replace the providers with stubs of the same signatures.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.core.alerts import VISIBLE_ALERT_TYPES, alert_entity
from app.core.models import AlertStatus, RoleName, User
from app.modules.access import stats as access_stats
from app.modules.assignments import service as assignments_service
from app.modules.dashboard import repository
from app.modules.dashboard.schemas import DashboardSummary, RecentAlert, RoleCounts
from app.modules.inventory import service as inventory_service
from app.modules.reservations import stats as reservations_stats
from app.modules.subscriptions import stats as subscriptions_stats

try:
    import app.modules.facilities.stats as facilities_stats
except ModuleNotFoundError as missing:  # not merged yet (F3 / Hilana)
    if missing.name != "app.modules.facilities.stats":
        raise  # the file exists but imports something broken: do not hide that
    facilities_stats = None

RECENT_ALERTS_LIMIT = 5

StatsProvider = Callable[[Session], Mapping[str, int]]
AssignedQtyProvider = Callable[..., Mapping[int, int]]
CountProvider = Callable[[Session], int | None]

# Who works with each Proje 3 count (P3-K5).
_RECEPTION = frozenset({RoleName.YONETICI, RoleName.TEKNIK_PERSONEL})
COUNT_ROLES: dict[str, frozenset[RoleName]] = {
    "todays_reservations": _RECEPTION,
    "inside_now": _RECEPTION,
    "payment_pending": _RECEPTION,
    "postponed_reservations": _RECEPTION,
    "pending_equipment_requests": frozenset({RoleName.YONETICI, RoleName.DEPO_SORUMLUSU}),
}


def _role_counts() -> dict[str, CountProvider]:
    return {
        "todays_reservations": reservations_stats.count_today,
        "inside_now": access_stats.count_inside,
        "payment_pending": subscriptions_stats.count_payment_pending,
        "postponed_reservations": reservations_stats.count_postponed,
        "pending_equipment_requests": reservations_stats.count_pending_equipment_requests,
    }


@dataclass(frozen=True)
class Providers:
    inventory_stats: StatsProvider | None
    assignments_stats: StatsProvider | None
    assigned_qty_by_equipment: AssignedQtyProvider | None
    facilities_stats: StatsProvider | None
    role_counts: Mapping[str, CountProvider] = field(default_factory=_role_counts)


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

    role = RoleName(user.role.role_name)
    visible = VISIBLE_ALERT_TYPES[role]
    alerts = repository.open_alerts(session, visible, RECENT_ALERTS_LIMIT)

    return DashboardSummary(
        total_products=inventory["total_products"],
        total_quantity=total_quantity,
        low_stock_products=inventory["low_stock_products"],
        **assignments,
        **facilities,
        role_counts=RoleCounts(
            **{
                key: count(session)
                for key, count in providers.role_counts.items()
                if role in COUNT_ROLES[key]
            }
        ),
        recent_alerts=[
            RecentAlert(
                alert_id=alert.alert_id,
                alert_type=alert.alert_type,
                message=alert.message,
                is_read=alert.status != AlertStatus.ACIK,
                created_at=alert.created_at,
                **alert_entity(alert),
            )
            for alert in alerts
        ],
    )
