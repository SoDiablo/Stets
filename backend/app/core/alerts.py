"""Alert infrastructure (FR-12–FR-15, FR-21, FR-30). Modules decide *when* to call these.

| Alert            | Identifying target | Raised / resolved by      |
|------------------|--------------------|---------------------------|
| DUSUK_STOK       | equipment_id       | inventory (Lina)          |
| IADE_GECIKTI     | assignment_id      | assignments (Hussam)      |
| BAKIM_YAKLASIYOR | plan_id            | maintenance (Hilana)      |
| BAKIM_GECIKTI    | plan_id            | maintenance (Hilana)      |

Duplicate rule (FR-15, BR-03, D-09): while an *open* alert (ACIK or OKUNDU) of the same type
exists for the same target, `raise_alert` creates nothing and returns None.

Concurrency: call these inside the transaction that holds the lock on the target row (the
inventory services lock the equipment row with SELECT … FOR UPDATE; scheduled jobs run in a
single process), so two transactions cannot both pass the duplicate check.
"""

from collections.abc import Iterable
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.models import Alert, AlertStatus, AlertType, RoleName
from app.core.time import utc_now

OPEN_STATUSES = (AlertStatus.ACIK, AlertStatus.OKUNDU)
MESSAGE_MAX_LENGTH = 500

# Who sees which alerts (system-architecture §5 "Alerts" row, D-19): the dashboard and the
# notification bell show only these types to a role.
VISIBLE_ALERT_TYPES: dict[RoleName, frozenset[AlertType]] = {
    RoleName.YONETICI: frozenset(AlertType),
    RoleName.DEPO_SORUMLUSU: frozenset({AlertType.DUSUK_STOK, AlertType.IADE_GECIKTI}),
    RoleName.TEKNIK_PERSONEL: frozenset({AlertType.BAKIM_YAKLASIYOR, AlertType.BAKIM_GECIKTI}),
    # Members get per-user notifications (P3-K3), never the staff alerts.
    RoleName.UYE: frozenset(),
}

IDENTIFYING_TARGET: dict[AlertType, str] = {
    AlertType.DUSUK_STOK: "equipment_id",
    AlertType.IADE_GECIKTI: "assignment_id",
    AlertType.BAKIM_YAKLASIYOR: "plan_id",
    AlertType.BAKIM_GECIKTI: "plan_id",
}


#: The record a click on the alert opens, named as in the audit log.
ALERT_ENTITY = {
    "equipment_id": "equipment",
    "assignment_id": "assignment",
    "plan_id": "maintenance_plan",
}


def alert_entity(alert: Alert) -> dict[str, Any]:
    target = IDENTIFYING_TARGET[alert.alert_type]
    return {"entity_type": ALERT_ENTITY[target], "entity_id": getattr(alert, target)}


def raise_alert(
    session: Session,
    alert_type: AlertType,
    message: str,
    *,
    equipment_id: int | None = None,
    facility_id: int | None = None,
    assignment_id: int | None = None,
    plan_id: int | None = None,
) -> Alert | None:
    """Create an ACIK alert unless an open one of the same type exists for the same target.

    Returns the new alert, or None when a duplicate was prevented. Never commits.
    """
    alert_type = AlertType(alert_type)
    targets = {
        "equipment_id": equipment_id,
        "facility_id": facility_id,
        "assignment_id": assignment_id,
        "plan_id": plan_id,
    }
    key = IDENTIFYING_TARGET[alert_type]
    if targets[key] is None:
        raise ValueError(f"{alert_type.value} alerts require {key}")
    message = message.strip()
    if not message or len(message) > MESSAGE_MAX_LENGTH:
        raise ValueError(f"message must contain 1–{MESSAGE_MAX_LENGTH} characters")

    existing = session.scalar(
        select(Alert.alert_id)
        .where(
            Alert.alert_type == alert_type,
            getattr(Alert, key) == targets[key],
            Alert.status.in_(OPEN_STATUSES),
        )
        .limit(1)
    )
    if existing is not None:
        return None

    alert = Alert(
        alert_type=alert_type,
        message=message,
        status=AlertStatus.ACIK,
        created_at=utc_now(),
        **targets,
    )
    session.add(alert)
    session.flush()
    return alert


def resolve_alerts(
    session: Session,
    alert_type: AlertType | Iterable[AlertType],
    *,
    equipment_id: int | None = None,
    facility_id: int | None = None,
    assignment_id: int | None = None,
    plan_id: int | None = None,
) -> int:
    """Set matching open alerts (ACIK/OKUNDU) to COZULDU; return how many were resolved.

    `alert_type` may be one type or several (e.g. both maintenance alerts of a plan).
    At least one target is required, so a call can never resolve every alert. Never commits.
    """
    types = [AlertType(alert_type)] if isinstance(alert_type, str) else list(alert_type)
    types = [AlertType(item) for item in types]
    if not types:
        raise ValueError("at least one alert type is required")
    targets = {
        "equipment_id": equipment_id,
        "facility_id": facility_id,
        "assignment_id": assignment_id,
        "plan_id": plan_id,
    }
    conditions = [
        getattr(Alert, name) == value for name, value in targets.items() if value is not None
    ]
    if not conditions:
        raise ValueError("at least one target id is required")

    result = session.execute(
        update(Alert)
        .where(Alert.alert_type.in_(types), Alert.status.in_(OPEN_STATUSES), *conditions)
        .values(status=AlertStatus.COZULDU)
        .execution_options(synchronize_session="fetch")
    )
    return result.rowcount
