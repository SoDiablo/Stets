"""Dashboard (summary cards and open alerts) - database access.

Owner: Kusai (SoDiablo). K1 / M2-KUS-05.

Queries only, no business rules. Only this module's service.py imports it.
The counts themselves come from the providers' stats(); this file reads only core tables.
"""

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.alerts import OPEN_STATUSES
from app.core.models import Alert, AlertType


def open_alerts(session: Session, alert_types: Iterable[AlertType], limit: int) -> list[Alert]:
    """Newest open (ACIK or OKUNDU) alerts of the given types."""
    types = list(alert_types)
    if not types:
        return []
    statement = (
        select(Alert)
        .where(Alert.status.in_(OPEN_STATUSES), Alert.alert_type.in_(types))
        .order_by(Alert.created_at.desc(), Alert.alert_id.desc())
        .limit(limit)
    )
    return list(session.scalars(statement))
