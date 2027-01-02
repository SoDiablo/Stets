"""[#175] Subscription plans: roles, editing, offer periods, prices and the month rule."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.models import AuditLog, RoleName
from app.core.time import today_local
from app.modules.subscriptions.models import Subscription, SubscriptionPlan, SubscriptionType
from app.modules.subscriptions.periods import month_end
from app.modules.subscriptions.pricing import final_price
from tests.factories import make_member, make_subscription

URL = "/api/v1/subscription-plans"
SUBSCRIPTIONS = "/api/v1/subscriptions"
DAY = timedelta(days=1)
DEFAULTS = ["Sınırsız Aylık", "Sınırsız (tarih seçerek)", "Paket 8 Saat", "Sabit Saat (haftalık)"]


@pytest.fixture
def teknik(client_as):
    return client_as(RoleName.TEKNIK_PERSONEL)


def plan_id(session, name: str = "Sınırsız Aylık") -> int:
    return session.scalars(
        select(SubscriptionPlan.plan_id).where(SubscriptionPlan.name == name)
    ).one()


def body(**values) -> dict:
    return {
        "name": "Deneme",
        "subscription_type": "SINIRSIZ",
        "duration_kind": "AYLIK",
        "price": "750.00",
    } | values


def fields(response) -> dict:
    assert response.status_code == 400, response.text
    return response.json()["error"]["details"]["fields"]


@pytest.mark.parametrize(
    ("start", "end"),
    [
        (date(2027, 1, 2), date(2027, 2, 1)),  # 31 days
        (date(2027, 4, 10), date(2027, 5, 9)),  # 30 days
        (date(2027, 2, 1), date(2027, 3, 2)),  # February: lengthened to 30 days
        (date(2028, 2, 1), date(2028, 3, 1)),  # leap year: 29 days become 30
        (date(2027, 1, 31), date(2027, 3, 1)),  # the next month has no 31st
        (date(2028, 1, 31), date(2028, 2, 29)),
        (date(2027, 12, 15), date(2028, 1, 14)),
    ],
)
def test_the_month_rule(start: date, end: date):
    assert month_end(start) == end
    assert (end - start).days + 1 >= 30


def test_the_final_price_is_rounded_to_cents():
    assert final_price(Decimal("99.99"), Decimal("12.5"), None) == Decimal("87.49")
    assert final_price(Decimal("1000"), None, Decimal("900")) == Decimal("900.00")
    assert final_price(Decimal("1000"), Decimal(100), None) == 0


def test_the_default_plans_are_there_and_new_ones_come_last(teknik):
    created = teknik.post(URL, json=body()).json()

    assert [plan["name"] for plan in teknik.get(URL).json()] == [*DEFAULTS, "Deneme"]
    assert (created["price"], created["is_active"], created["is_offered"]) == ("750.00", True, True)


@pytest.mark.parametrize("role", [RoleName.DEPO_SORUMLUSU, RoleName.UYE])
def test_only_yonetici_and_teknik(client_as, db_session, role):
    client, key = client_as(role), plan_id(db_session)

    assert client.get(URL).status_code == 403
    assert client.post(URL, json=body()).status_code == 403
    assert client.patch(f"{URL}/{key}", json={"price": "1.00"}).status_code == 403
    assert client.get(f"{URL}/{key}/quote?starts_on=2027-01-02").status_code == 403


def test_a_price_change_is_audited_and_never_reaches_old_subscriptions(
    client_as, teknik, db_session
):
    key = plan_id(db_session)
    member = make_member(db_session)
    sold = teknik.post(
        SUBSCRIPTIONS,
        json={
            "member_user_id": member.user_id,
            "subscription_type": "SINIRSIZ",
            "plan_id": key,
            "starts_on": "2027-01-02",
            "ends_on": "2027-02-01",
        },
    ).json()

    changed = client_as(RoleName.YONETICI).patch(f"{URL}/{key}", json={"price": "1250.00"})

    assert changed.json()["price"] == "1250.00"
    details = db_session.scalars(
        select(AuditLog.details).where(AuditLog.action == "SUBSCRIPTION_PLAN_UPDATED")
    ).one()
    assert details["changes"] == {"price": {"old": "1000.00", "new": "1250.00"}}
    old = teknik.get(f"{SUBSCRIPTIONS}/{sold['subscription_id']}").json()
    assert (old["list_price"], old["price"]) == ("1000.00", "1000.00")


@pytest.mark.parametrize(
    ("values", "field"),
    [
        ({"name": "Sınırsız Aylık"}, "name"),
        ({"subscription_type": "PAKET"}, "package_hours"),
        ({"package_hours": 8}, "package_hours"),
        ({"price": "0"}, "price"),
        ({"price": "10.005"}, "price"),
        ({"availability_kind": "TARIH_ARALIGI"}, "available_from"),
        (
            {
                "availability_kind": "TARIH_ARALIGI",
                "available_from": "2027-02-01",
                "available_until": "2027-01-31",
            },
            "available_until",
        ),
    ],
)
def test_a_wrong_plan_is_refused(teknik, values, field):
    assert field in fields(teknik.post(URL, json=body(**values)))


def test_type_duration_and_deleting_are_not_possible(teknik, db_session):
    url = f"{URL}/{plan_id(db_session)}"

    assert teknik.patch(url, json={"subscription_type": "PAKET"}).status_code == 400
    assert teknik.patch(url, json={"price": None}).status_code == 400
    assert teknik.delete(url).status_code == 405
    assert teknik.patch(f"{URL}/999999", json={"price": "1.00"}).status_code == 404


def test_offer_periods_show_and_hide_a_card(teknik, db_session):
    today = today_local()
    month = teknik.post(URL, json=body(name="Bir ay", availability_kind="BIR_AY")).json()
    assert month["available_from"] == today.isoformat()
    assert month["available_until"] == month_end(today).isoformat()

    def offered() -> set[str]:
        return {plan["name"] for plan in teknik.get(f"{URL}?offered=true").json()}

    ranged = body(name="Kampanya", availability_kind="TARIH_ARALIGI")
    ended = {"available_from": str(today - DAY * 9), "available_until": str(today - DAY)}
    key = teknik.post(URL, json=ranged | ended).json()["plan_id"]
    assert offered() == {*DEFAULTS, "Bir ay"}

    teknik.patch(f"{URL}/{key}", json={"available_until": str(today)})  # extended: back by itself
    teknik.patch(f"{URL}/{month['plan_id']}", json={"is_active": False})
    assert offered() == {*DEFAULTS, "Kampanya"}

    teknik.patch(f"{URL}/{key}", json={"available_from": str(today + DAY), "available_until": None})
    sale = {
        "member_user_id": make_member(db_session).user_id,
        "subscription_type": "SINIRSIZ",
        "starts_on": str(today),
        "ends_on": str(today + DAY * 30),
    }
    refused = teknik.post(SUBSCRIPTIONS, json=sale | {"plan_id": month["plan_id"]})
    assert fields(refused)["plan_id"] == "Bu plan artık sunulmuyor. Başka bir plan seçin."


def test_the_order_is_saved_as_a_whole(teknik):
    ids = [plan["plan_id"] for plan in teknik.get(URL).json()]

    saved = teknik.patch(f"{URL}/order", json={"plan_ids": ids[::-1]}).json()

    assert [plan["plan_id"] for plan in saved] == ids[::-1]
    assert teknik.patch(f"{URL}/order", json={"plan_ids": ids[:2]}).status_code == 409


def test_the_quote_fills_in_dates_and_price(teknik, db_session):
    monthly = teknik.get(f"{URL}/{plan_id(db_session)}/quote?starts_on=2027-02-01").json()
    assert monthly == {
        "starts_on": "2027-02-01",
        "ends_on": "2027-03-02",
        "days": 30,
        "list_price": "1000.00",
    }
    chosen = f"{URL}/{plan_id(db_session, 'Sınırsız (tarih seçerek)')}/quote?starts_on=2027-02-01"
    assert "ends_on" in fields(teknik.get(chosen))
    assert teknik.get(f"{chosen}&ends_on=2027-02-15").json()["list_price"] == "500.00"


# --- Price of one member (4.2) --------------------------------------------------------------------


@pytest.fixture
def sell(teknik, db_session):
    member = make_member(db_session)

    def post(plan: str = "Sınırsız Aylık", **values):
        kind = "PAKET" if "Paket" in plan else "SINIRSIZ"
        return teknik.post(
            SUBSCRIPTIONS,
            json={
                "member_user_id": member.user_id,
                "subscription_type": kind,
                "plan_id": plan_id(db_session, plan),
                "starts_on": "2027-01-02",
                "ends_on": "2027-02-01",
                **({"package_hours": 8} if kind == "PAKET" else {}),
            }
            | values,
        )

    return post


def test_a_discount_or_a_special_price_belongs_to_one_subscription(sell, teknik):
    discount = sell(discount_percent="10", price_reason="Düzenli üye")
    assert discount.status_code == 201, discount.text
    shown = teknik.get(f"{SUBSCRIPTIONS}/{discount.json()['subscription_id']}").json()
    assert (shown["list_price"], shown["price"]) == ("1000.00", "900.00")
    assert shown["payment_state"] in {"ODEME_BEKLENIYOR", "GECIKTI"}

    special = sell(custom_price="850.50", confirm_overlap=True).json()
    shown = teknik.get(f"{SUBSCRIPTIONS}/{special['subscription_id']}").json()
    assert (shown["custom_price"], shown["price"]) == ("850.50", "850.50")
    assert teknik.get(URL).json()[0]["price"] == "1000.00"


@pytest.mark.parametrize(
    "values",
    [
        {"discount_percent": "10", "custom_price": "900"},
        {"renewal_discount_percent": "10", "renewal_price": "900"},
        {"discount_percent": "101"},
        {"discount_percent": "-1"},
        {"custom_price": "-5"},
        {"price": "1"},  # the client never sends the final price
    ],
)
def test_wrong_prices_are_refused(sell, values):
    assert sell(**values).status_code == 400


def test_a_price_needs_a_plan_and_the_plan_its_type(sell):
    assert "plan_id" in fields(sell(plan_id=None, discount_percent="10"))
    assert "plan_id" in fields(
        sell("Paket 8 Saat", subscription_type="SINIRSIZ", package_hours=None)
    )


def test_a_free_subscription_is_paid_at_once(sell, teknik):
    item = sell(discount_percent="100").json()

    shown = teknik.get(f"{SUBSCRIPTIONS}/{item['subscription_id']}").json()
    assert (shown["price"], shown["payment_state"]) == ("0.00", "ODENDI")


def test_an_overlap_needs_a_confirmation(sell, db_session):
    first = sell().json()

    refused = sell(starts_on="2027-02-01", ends_on="2027-03-02")

    assert refused.status_code == 409
    error = refused.json()["error"]
    assert error["details"] == {"overlapping_subscription_ids": [first["subscription_id"]]}
    assert "02.01.2027 – 01.02.2027" in error["message"]
    assert sell("Paket 8 Saat").status_code == 201  # another type
    assert sell(starts_on="2027-02-02", ends_on="2027-03-03").status_code == 201
    assert sell(confirm_overlap=True).status_code == 201


def test_subscriptions_without_a_plan_still_work(teknik, db_session):
    item = make_subscription(db_session)
    shown = teknik.get(f"{SUBSCRIPTIONS}/{item.subscription_id}").json()

    assert (shown["plan_name"], shown["price"], shown["remaining_amount"]) == (None, None, None)
    assert shown["payment_state"] == "ODEME_BEKLENIYOR"
    assert db_session.get(Subscription, item.subscription_id).subscription_type == (
        SubscriptionType.SINIRSIZ
    )
