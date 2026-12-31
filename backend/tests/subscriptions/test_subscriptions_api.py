"""[P3-L1] #125 — staff API: GET /subscriptions, GET /subscriptions/{id}, POST /subscriptions.

The router is not registered in app/main.py yet (shared file, waits for Kusai): it lives in
subscriptions/pending_router.py. These tests mount it on the app for each test and restore the
app's routes afterwards, so the rest of the suite sees the app unchanged.
"""

from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import AuditAction
from app.core.models import AuditLog, RoleName
from app.core.time import frozen_time
from app.main import API_PREFIX, app
from app.modules.subscriptions import service
from app.modules.subscriptions.models import (
    CreditMovement,
    CreditMovementType,
    CreditPool,
    Subscription,
    SubscriptionStatus,
    SubscriptionType,
)
from app.modules.subscriptions.pending_router import router
from app.modules.subscriptions.schemas import SubscriptionCreate
from tests.factories import make_credit_movement, make_member, make_subscription, make_user

URL = "/api/v1/subscriptions"


@pytest.fixture(autouse=True)
def mounted_router() -> Iterator[None]:
    routes = list(app.router.routes)
    app.include_router(router, prefix=API_PREFIX)
    app.openapi_schema = None
    try:
        yield
    finally:
        app.router.routes[:] = routes
        app.openapi_schema = None


def body(member_user_id: int, subscription_type: str = "SINIRSIZ", **extra) -> dict:
    return {
        "member_user_id": member_user_id,
        "subscription_type": subscription_type,
        "starts_on": "2027-01-04",
        "ends_on": "2027-02-03",
        **extra,
    }


def count(session: Session, model) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


# --- Roles ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("role", [RoleName.YONETICI, RoleName.TEKNIK_PERSONEL])
def test_yonetici_and_teknik_personel_use_the_api(client_as, db_session, role):
    api = client_as(role)
    member = make_member(db_session)

    created = api.post(URL, json=body(member.user_id))
    assert created.status_code == 201, created.text
    subscription_id = created.json()["subscription_id"]
    assert api.get(URL).status_code == 200
    assert api.get(f"{URL}/{subscription_id}").status_code == 200


def test_depo_sorumlusu_and_members_are_refused(client_as, db_session):
    member = make_member(db_session)
    subscription = make_subscription(db_session, member)
    for api in (client_as(RoleName.DEPO_SORUMLUSU), client_as(user=member)):
        assert api.get(URL).status_code == 403
        assert api.get(f"{URL}/{subscription.subscription_id}").status_code == 403
        response = api.post(URL, json=body(member.user_id))
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "FORBIDDEN"
    assert count(db_session, Subscription) == 1


def test_without_a_session_the_answer_is_401(client):
    assert client.get(URL).status_code == 401
    assert client.post(URL, json=body(1)).status_code == 401


def test_there_is_no_delete(yonetici_client, db_session):
    subscription = make_subscription(db_session)

    response = yonetici_client.delete(f"{URL}/{subscription.subscription_id}")

    assert response.status_code == 405


# --- POST ---------------------------------------------------------------------------------------


def test_creating_an_unlimited_subscription(teknik_client, db_session):
    member = make_member(db_session, full_name="Elif Şahin")

    response = teknik_client.post(URL, json=body(member.user_id))

    assert response.status_code == 201, response.text
    data = response.json()
    assert data["member_user_id"] == member.user_id
    assert data["member_name"] == "Elif Şahin"
    assert data["subscription_type"] == "SINIRSIZ"
    assert (data["starts_on"], data["ends_on"], data["grace_ends_on"]) == (
        "2027-01-04",
        "2027-02-03",
        "2027-02-08",
    )
    assert (data["payment_status"], data["status"]) == ("ODEME_BEKLENIYOR", "AKTIF")
    assert data["created_by_name"] == teknik_client.user.full_name
    assert (data["package_hours"], data["remaining_hours"], data["movements"]) == (None, None, [])


def test_creating_a_package_writes_its_hours_in_the_same_request(yonetici_client, db_session):
    member = make_member(db_session)

    response = yonetici_client.post(URL, json=body(member.user_id, "PAKET", package_hours=8))

    assert response.status_code == 201, response.text
    data = response.json()
    assert (data["package_hours"], data["remaining_hours"]) == (8, 8)
    [movement] = data["movements"]
    assert (movement["movement_type"], movement["pool"], movement["hours"]) == ("PAKET", "PAKET", 8)
    assert movement["created_by_name"] == yonetici_client.user.full_name


@pytest.mark.parametrize(
    ("extra", "field", "message"),
    [
        (
            {"starts_on": "2027-02-03", "ends_on": "2027-01-04"},
            "ends_on",
            "Bitiş tarihi başlangıç tarihinden önce olamaz.",
        ),
        ({"subscription_type": "PAKET"}, "package_hours", "Paket abonelikte aylık saat hakkı"),
        (
            {"subscription_type": "PAKET", "package_hours": 0},
            "package_hours",
            "Saat hakkı 1 veya daha büyük bir tam sayı olmalıdır.",
        ),
        ({"package_hours": 8}, "package_hours", "Saat hakkı yalnızca paket abonelikte girilir."),
        ({"subscription_type": "SABIT_SAAT"}, "subscription_type", ""),
        ({"facility_id": 3}, "facility_id", "Bu alana izin verilmez."),
        ({"payment_status": "ODENDI"}, "payment_status", "Bu alana izin verilmez."),
        ({"starts_on": "2027-02-30"}, "starts_on", ""),
    ],
)
def test_invalid_input_is_a_400_with_the_field_message(
    yonetici_client, db_session, extra, field, message
):
    member = make_member(db_session)

    response = yonetici_client.post(URL, json=body(member.user_id) | extra)

    assert response.status_code == 400, response.text
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["details"]["fields"][field].startswith(message)
    assert count(db_session, Subscription) == 0


@pytest.mark.parametrize(
    ("target", "message"),
    [
        ("staff", "Abonelik yalnızca üye hesabına tanımlanır."),
        ("passive", "Pasif üye hesabına abonelik tanımlanamaz."),
        ("unknown", "Üye hesabı bulunamadı."),
    ],
)
def test_only_an_active_member_account_is_accepted(yonetici_client, db_session, target, message):
    member_user_id = {
        "staff": lambda: make_user(db_session, RoleName.DEPO_SORUMLUSU).user_id,
        "passive": lambda: make_member(db_session, is_active=False).user_id,
        "unknown": lambda: 999_999,
    }[target]()

    response = yonetici_client.post(URL, json=body(member_user_id))

    assert response.status_code == 400
    assert response.json()["error"]["details"]["fields"] == {"member_user_id": message}


def test_a_failure_after_the_insert_leaves_nothing_behind(db_session, monkeypatch):
    """create_subscription commits only at the end: when writing the package hours fails, the
    subscription row goes too (the request's session is closed without commit = rollback)."""
    actor = make_user(db_session, RoleName.YONETICI)
    member = make_member(db_session)
    before = (count(db_session, Subscription), count(db_session, CreditMovement))

    def broken(*_args, **_kwargs):
        raise RuntimeError("database went away")

    monkeypatch.setattr(service, "_add", broken)
    data = SubscriptionCreate(
        member_user_id=member.user_id,
        subscription_type="PAKET",
        starts_on=date(2027, 1, 4),
        ends_on=date(2027, 2, 3),
        package_hours=8,
    )
    with pytest.raises(RuntimeError):
        service.create_subscription(db_session, actor, data)
    db_session.rollback()

    assert (count(db_session, Subscription), count(db_session, CreditMovement)) == before


@pytest.mark.xfail(
    strict=True,
    reason="BLOCKED: AuditAction.SUBSCRIPTION_CREATED is missing in core/audit.py (Kusai). "
    "When it is added this test passes (XPASS fails the run): then remove this mark.",
)
def test_creating_a_subscription_writes_an_audit_entry(yonetici_client, db_session):
    member = make_member(db_session)

    response = yonetici_client.post(URL, json=body(member.user_id))

    entry = db_session.scalar(
        select(AuditLog).where(
            AuditLog.entity_type == "subscription",
            AuditLog.entity_id == response.json()["subscription_id"],
        )
    )
    assert entry is not None
    assert entry.action == AuditAction("SUBSCRIPTION_CREATED")
    assert entry.user_id == yonetici_client.user.user_id


# --- GET list -----------------------------------------------------------------------------------


def test_the_list_filters_by_member_type_and_status(yonetici_client, db_session):
    elif_ = make_member(db_session, full_name="Elif Şahin", email="elif.sahin@test.local")
    can = make_member(db_session, full_name="Can Demir")
    unlimited = make_subscription(db_session, elif_)
    package = make_subscription(
        db_session, elif_, subscription_type=SubscriptionType.PAKET, package_hours=8
    )
    closed = make_subscription(db_session, can, status=SubscriptionStatus.KAPANDI)

    def ids(**params) -> list[int]:
        response = yonetici_client.get(URL, params=params)
        assert response.status_code == 200, response.text
        return [item["subscription_id"] for item in response.json()["items"]]

    everything = ids()
    assert set(everything) == {
        unlimited.subscription_id,
        package.subscription_id,
        closed.subscription_id,
    }
    assert ids(q="şahin") == [package.subscription_id, unlimited.subscription_id]
    assert ids(q="ELIF.SAHIN") == [package.subscription_id, unlimited.subscription_id]
    assert ids(member_user_id=can.user_id) == [closed.subscription_id]
    assert ids(subscription_type="PAKET") == [package.subscription_id]
    assert ids(status="KAPANDI") == [closed.subscription_id]
    assert ids(status="AKTIF", subscription_type="SINIRSIZ", q="Elif") == [
        unlimited.subscription_id
    ]


def test_the_list_is_paged_and_shows_the_package_balance(yonetici_client, db_session):
    member = make_member(db_session)
    package = make_subscription(
        db_session, member, subscription_type=SubscriptionType.PAKET, package_hours=8
    )
    for movement_type, hours in ((CreditMovementType.PAKET, 8), (CreditMovementType.KULLANIM, -3)):
        make_credit_movement(
            db_session,
            member,
            pool=CreditPool.PAKET,
            subscription_id=package.subscription_id,
            movement_type=movement_type,
            hours=hours,
        )
    for _ in range(2):
        make_subscription(db_session, member)

    first = yonetici_client.get(URL, params={"page_size": 2, "sort": "-created_at"}).json()
    rest = yonetici_client.get(URL, params={"page_size": 2, "page": 2}).json()

    assert (first["total"], first["page"], first["page_size"], len(first["items"])) == (3, 1, 2, 2)
    assert len(rest["items"]) == 1
    listed = {item["subscription_id"]: item for item in first["items"] + rest["items"]}
    assert listed[package.subscription_id]["remaining_hours"] == 5


def test_an_unknown_sort_field_is_a_400(yonetici_client):
    response = yonetici_client.get(URL, params={"sort": "password"})

    assert response.status_code == 400
    assert "sort" in response.json()["error"]["details"]["fields"]


def test_the_period_tells_where_the_dates_stand_today(client_as, db_session):
    day = timedelta(days=1)
    today = date(2027, 3, 10)
    member = make_member(db_session)
    cases = {
        "BASLAMADI": make_subscription(
            db_session, member, starts_on=today + day, ends_on=today + day * 30
        ),
        "GECERLI": make_subscription(db_session, member, starts_on=today, ends_on=today + day * 30),
        "EK_SURE": make_subscription(
            db_session, member, starts_on=date(2027, 2, 1), ends_on=today - day
        ),
        "BITTI": make_subscription(
            db_session, member, starts_on=date(2027, 2, 1), ends_on=today - day * 6
        ),
    }

    # The session is opened inside the frozen time, otherwise its token would look expired.
    with frozen_time(datetime(2027, 3, 10, 9, 0, tzinfo=UTC)):
        response = client_as(RoleName.YONETICI).get(URL, params={"member_user_id": member.user_id})
    assert response.status_code == 200, response.text
    items = response.json()["items"]

    period = {item["subscription_id"]: (item["period"], item["status"]) for item in items}
    assert period == {
        subscription.subscription_id: (name, "AKTIF") for name, subscription in cases.items()
    }


# --- GET detail ---------------------------------------------------------------------------------


def test_the_detail_shows_the_package_movements_newest_first(teknik_client, db_session):
    member = make_member(db_session)
    other = make_member(db_session)
    package = make_subscription(
        db_session, member, subscription_type=SubscriptionType.PAKET, package_hours=4
    )
    granted = make_credit_movement(
        db_session,
        member,
        pool=CreditPool.PAKET,
        subscription_id=package.subscription_id,
        movement_type=CreditMovementType.PAKET,
        hours=4,
        created_by=teknik_client.user.user_id,
    )
    used = make_credit_movement(
        db_session,
        member,
        pool=CreditPool.PAKET,
        subscription_id=package.subscription_id,
        movement_type=CreditMovementType.KULLANIM,
        hours=-1,
        note="Randevu",
    )
    make_credit_movement(db_session, member, hours=2)  # TELAFI: on the account
    make_credit_movement(db_session, other, hours=5)  # another member

    response = teknik_client.get(f"{URL}/{package.subscription_id}")

    assert response.status_code == 200, response.text
    data = response.json()
    assert data["remaining_hours"] == 3
    assert data["member_makeup_hours"] == 2
    assert [item["movement_id"] for item in data["movements"]] == [
        used.movement_id,
        granted.movement_id,
    ]
    assert data["movements"][0]["created_by_name"] is None  # the system
    assert data["movements"][0]["note"] == "Randevu"
    assert data["movements"][1]["created_by_name"] == teknik_client.user.full_name
    assert data["movements"][0]["created_at"].endswith("Z")


def test_an_unknown_subscription_is_a_404(yonetici_client):
    response = yonetici_client.get(f"{URL}/999999")

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Abonelik bulunamadı."
