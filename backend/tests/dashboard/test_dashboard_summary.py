"""GET /dashboard/summary — K1 (FR-38, F6). Owner: Kusai.

The members' stats() functions are replaced by stubs with exactly the integration-map signatures
(Plan: stub providers only in Kusai's tests). When a real provider is merged,
`test_real_providers_keep_the_agreed_signature` checks it against the same signature.
"""

import inspect
from collections.abc import Iterator
from dataclasses import replace
from datetime import timedelta

import pytest
from sqlalchemy.orm import Session

from app.core.models import AlertStatus, AlertType, RoleName
from app.core.time import utc_now
from app.main import app
from app.modules.dashboard import service
from app.modules.dashboard.schemas import RoleCounts
from app.modules.dashboard.service import Providers
from tests.clients import ApiClient
from tests.factories import STAFF_ROLES, make_alert, make_member

URL = "/api/v1/dashboard/summary"
COUNT_FIELDS = (
    "total_products",
    "total_quantity",
    "low_stock_products",
    "active_assignments",
    "overdue_assignments",
    "open_faults",
    "upcoming_maintenance",
    "overdue_maintenance",
)


# --- Stubs with the integration-map signatures ---------------------------------------------------


class Calls:
    def __init__(self) -> None:
        self.sessions: list[Session] = []


def stub_providers(calls: Calls | None = None) -> Providers:
    calls = calls or Calls()

    def inventory_stats(session: Session) -> dict[str, int]:
        calls.sessions.append(session)
        return {"total_products": 128, "warehouse_and_faulty_qty": 1200, "low_stock_products": 3}

    def assignments_stats(session: Session) -> dict[str, int]:
        calls.sessions.append(session)
        return {"active_assignments": 42, "overdue_assignments": 2}

    def get_assigned_qty_by_equipment(
        session: Session, equipment_ids: list[int] | None = None
    ) -> dict[int, int]:
        calls.sessions.append(session)
        return {1: 30, 2: 20}

    def facilities_stats(session: Session) -> dict[str, int]:
        calls.sessions.append(session)
        return {"open_faults": 5, "upcoming_maintenance": 2, "overdue_maintenance": 1}

    return Providers(
        inventory_stats=inventory_stats,
        assignments_stats=assignments_stats,
        assigned_qty_by_equipment=get_assigned_qty_by_equipment,
        facilities_stats=facilities_stats,
    )


NO_PROVIDERS = Providers(None, None, None, None)


@pytest.fixture
def use_providers() -> Iterator:
    def install(providers: Providers) -> None:
        app.dependency_overrides[service.default_providers] = lambda: providers

    yield install
    app.dependency_overrides.pop(service.default_providers, None)


# --- Counts ---------------------------------------------------------------------------------------


def test_counts_come_from_the_providers(yonetici_client: ApiClient, use_providers, db_session):
    calls = Calls()
    use_providers(stub_providers(calls))

    response = yonetici_client.get(URL)

    assert response.status_code == 200
    body = response.json()
    assert {field: body[field] for field in COUNT_FIELDS} == {
        "total_products": 128,
        "total_quantity": 1250,  # 1200 in the warehouse + 30 + 20 on assignments (D-15)
        "low_stock_products": 3,
        "active_assignments": 42,
        "overdue_assignments": 2,
        "open_faults": 5,
        "upcoming_maintenance": 2,
        "overdue_maintenance": 1,
    }
    # Providers run in the request's own session (one transaction, integration-map §1).
    assert calls.sessions and all(session is db_session for session in calls.sessions)


def test_missing_providers_give_null_not_made_up_numbers(teknik_client: ApiClient, use_providers):
    use_providers(NO_PROVIDERS)

    body = teknik_client.get(URL).json()

    assert {field: body[field] for field in COUNT_FIELDS} == dict.fromkeys(COUNT_FIELDS)
    assert body["recent_alerts"] == []


def test_each_provider_fills_only_its_own_numbers(depo_client: ApiClient, use_providers):
    full = stub_providers()
    use_providers(Providers(None, full.assignments_stats, None, full.facilities_stats))

    body = depo_client.get(URL).json()

    assert body["total_products"] is None and body["low_stock_products"] is None
    assert body["active_assignments"] == 42 and body["open_faults"] == 5


def test_total_quantity_needs_both_parts(yonetici_client: ApiClient, use_providers):
    full = stub_providers()
    use_providers(Providers(full.inventory_stats, None, None, None))

    body = yonetici_client.get(URL).json()

    assert body["total_products"] == 128
    assert body["total_quantity"] is None  # assigned quantity unknown → no half sum


def test_zero_counts_stay_zero(yonetici_client: ApiClient, use_providers):
    def zeros(*keys: str):
        return lambda session: dict.fromkeys(keys, 0)

    use_providers(
        Providers(
            zeros("total_products", "warehouse_and_faulty_qty", "low_stock_products"),
            zeros("active_assignments", "overdue_assignments"),
            lambda session, equipment_ids=None: {},
            zeros("open_faults", "upcoming_maintenance", "overdue_maintenance"),
        )
    )

    body = yonetici_client.get(URL).json()

    assert {field: body[field] for field in COUNT_FIELDS} == dict.fromkeys(COUNT_FIELDS, 0)


@pytest.mark.parametrize("role_client", STAFF_ROLES, indirect=True)
def test_every_staff_role_may_open_the_dashboard(role_client: ApiClient, use_providers):
    use_providers(stub_providers())

    assert role_client.get(URL).status_code == 200


def test_anonymous_gets_401(client: ApiClient):
    assert client.get(URL).status_code == 401


# --- Proje 3 counts per role (P3-K5) ---------------------------------------------------------

RECEPTION_COUNTS = {
    "todays_reservations": 9,
    "inside_now": 4,
    "payment_pending": 3,
    "postponed_reservations": 2,
}
EQUIPMENT_COUNT = {"pending_equipment_requests": 6}


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        (RoleName.YONETICI, RECEPTION_COUNTS | EQUIPMENT_COUNT),
        (RoleName.TEKNIK_PERSONEL, RECEPTION_COUNTS),
        (RoleName.DEPO_SORUMLUSU, EQUIPMENT_COUNT),
    ],
)
def test_each_role_gets_only_its_own_counts(role, expected, client_as, use_providers):
    asked = []

    def provider(key: str, value: int):
        def count(session: Session) -> int:
            asked.append(key)
            return value

        return count

    counts = {k: provider(k, v) for k, v in (RECEPTION_COUNTS | EQUIPMENT_COUNT).items()}
    use_providers(replace(NO_PROVIDERS, role_counts=counts))

    body = client_as(role).get(URL).json()

    assert body["role_counts"] == expected  # no key at all for a count of another role
    assert set(asked) == set(expected)  # and it is not even computed


def test_an_unfilled_count_is_null_and_zero_stays_zero(depo_client, use_providers):
    key = "pending_equipment_requests"
    for value in (None, 0):
        use_providers(replace(NO_PROVIDERS, role_counts={key: lambda _s, value=value: value}))

        assert depo_client.get(URL).json()["role_counts"] == {key: value}


def test_every_real_count_has_roles_and_a_field():
    counts = service.default_providers().role_counts

    assert set(counts) == set(service.COUNT_ROLES) == set(RoleCounts.model_fields)
    assert all(parameters(count) == ["session"] for count in counts.values())


def test_the_auto_refresh_does_not_extend_the_session(yonetici_client, client_as, db_session):
    """The page repeats this request every 60 s; an idle user must still be logged out (NFR-05)."""
    response = yonetici_client.get(URL)

    assert response.status_code == 200
    assert "set-cookie" not in response.headers
    assert "set-cookie" in yonetici_client.get("/api/v1/auth/me").headers  # user actions still do
    assert client_as(user=make_member(db_session)).get(URL).status_code == 403


# --- Open alerts per role (D-19, architecture §5) ----------------------------------------------


@pytest.fixture
def one_alert_of_each_type(db_session: Session) -> dict[AlertType | str, int]:
    now = utc_now()
    created = {}
    for minutes, alert_type in enumerate(AlertType):
        alert = make_alert(db_session, alert_type, created_at=now - timedelta(minutes=minutes))
        created[alert_type] = alert.alert_id
    # Resolved and the newest of all: it would be the first item if status were not checked.
    created["resolved"] = make_alert(
        db_session,
        AlertType.DUSUK_STOK,
        status=AlertStatus.COZULDU,
        created_at=now + timedelta(minutes=1),
    ).alert_id
    make_alert(
        db_session,
        AlertType.BAKIM_GECIKTI,
        status=AlertStatus.OKUNDU,
        created_at=now - timedelta(days=1),
    )
    return created


@pytest.mark.parametrize(
    ("role", "expected"),
    [
        (RoleName.YONETICI, set(AlertType)),
        (RoleName.DEPO_SORUMLUSU, {AlertType.DUSUK_STOK, AlertType.IADE_GECIKTI}),
        (RoleName.TEKNIK_PERSONEL, {AlertType.BAKIM_YAKLASIYOR, AlertType.BAKIM_GECIKTI}),
    ],
)
def test_each_role_sees_only_its_open_alert_types(
    role, expected, client_as, use_providers, one_alert_of_each_type
):
    use_providers(NO_PROVIDERS)

    alerts = client_as(role).get(URL).json()["recent_alerts"]

    assert {alert["alert_type"] for alert in alerts} == {type_.value for type_ in expected}
    assert all(
        set(alert)
        == {
            "alert_id",
            "alert_type",
            "message",
            "entity_type",
            "entity_id",
            "is_read",
            "created_at",
        }
        for alert in alerts
    )


def test_resolved_alerts_are_hidden_and_read_ones_stay(
    yonetici_client, use_providers, one_alert_of_each_type
):
    use_providers(NO_PROVIDERS)

    alerts = yonetici_client.get(URL).json()["recent_alerts"]

    # 4 ACIK + 1 OKUNDU are open; the COZULDU one is not listed.
    listed = {alert["alert_id"] for alert in alerts}
    assert one_alert_of_each_type.pop("resolved") not in listed
    assert len(alerts) == 5
    assert set(one_alert_of_each_type.values()) <= listed


def test_alerts_are_newest_first_and_limited_to_five(
    yonetici_client, use_providers, db_session: Session
):
    use_providers(NO_PROVIDERS)
    now = utc_now()
    ids = [
        make_alert(db_session, created_at=now - timedelta(hours=hours)).alert_id
        for hours in range(7)
    ]

    alerts = yonetici_client.get(URL).json()["recent_alerts"]

    assert [alert["alert_id"] for alert in alerts] == ids[:5]
    assert alerts[0]["created_at"].endswith("Z")


# --- Provider contract guard -------------------------------------------------------------------


def parameters(function) -> list[str]:
    return list(inspect.signature(function).parameters)


def test_real_providers_keep_the_agreed_signature():
    """Skips nothing: unmerged providers are None; merged ones must match integration-map."""
    real = service.default_providers()
    stubs = stub_providers()
    for field in (
        "inventory_stats",
        "assignments_stats",
        "assigned_qty_by_equipment",
        "facilities_stats",
    ):
        provider = getattr(real, field)
        if provider is not None:
            assert parameters(provider) == parameters(getattr(stubs, field)), field


def test_default_providers_picks_up_a_merged_function(monkeypatch):
    def stats(session):
        return {}

    from app.modules.inventory import service as inventory_service

    monkeypatch.setattr(inventory_service, "stats", stats, raising=False)

    assert service.default_providers().inventory_stats is stats
