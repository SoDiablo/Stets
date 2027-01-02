"""[#175] Payments with amounts, corrections, the late rule, editing, notes, closing, history."""

from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import select

from app.core.models import AuditLog, RoleName
from app.core.time import format_date, frozen_time, today_local, utc_now
from app.modules.notifications.models import Notification
from app.modules.reservations.fixed_slots import slot_utc
from app.modules.reservations.models import ReservationStatus
from app.modules.subscriptions import jobs
from app.modules.subscriptions.models import (
    CreditMovementType,
    CreditPool,
    Subscription,
    SubscriptionPlan,
    SubscriptionStatus,
)
from app.modules.subscriptions.periods import month_end
from tests.factories import (
    make_credit_movement,
    make_facility,
    make_member,
    make_reservation,
    make_subscription,
)

URL = "/api/v1/subscriptions"
OVERVIEW = "/api/v1/subscription-payments"
HISTORY = "/api/v1/subscription-history"
DAY = timedelta(days=1)


@pytest.fixture
def teknik(client_as):
    return client_as(RoleName.TEKNIK_PERSONEL)


@pytest.fixture
def yonetici(client_as):
    return client_as(RoleName.YONETICI)


def priced(session, member=None, *, days_ago: int = 0, plan="Sınırsız Aylık", **values):
    """A subscription sold `days_ago` at the price of a plan."""
    found = session.scalars(select(SubscriptionPlan).where(SubscriptionPlan.name == plan)).one()
    starts_on = values.pop("starts_on", today_local() - DAY * days_ago)
    return make_subscription(
        session,
        member,
        **{
            "subscription_type": found.subscription_type,
            "plan_id": found.plan_id,
            "package_hours": found.package_hours,
            "starts_on": starts_on,
            "ends_on": month_end(starts_on),
            "list_price": found.price,
            "price": found.price,
        }
        | values,
    )


def pay(client, item: Subscription, amount, method="NAKIT", **values):
    return client.post(
        f"{URL}/{item.subscription_id}/payments",
        json={"amount": str(amount), "method": method} | values,
    )


def message(response, status: int) -> str:
    assert response.status_code == status, response.text
    return response.json()["error"]["message"]


def notices(session, member) -> list[str]:
    return list(
        session.scalars(
            select(Notification.message)
            .where(Notification.user_id == member.user_id)
            .order_by(Notification.notification_id)
        )
    )


def texts(client, query: str, url: str = HISTORY) -> list[str]:
    response = client.get(f"{url}?{query}")
    assert response.status_code == 200, response.text
    return [event["text"] for event in response.json()["items"]]


# --- Recording ------------------------------------------------------------------------------------


def test_partial_then_full_payment(teknik, db_session):
    member = make_member(db_session)
    item = priced(db_session, member)

    half = pay(teknik, item, 400, "HAVALE", note="İlk taksit").json()
    assert (half["payment_state"], half["paid_total"], half["remaining_amount"]) == (
        "KISMI",
        "400.00",
        "600.00",
    )
    assert (half["payment_status"], half["member_last_method"]) == ("ODEME_BEKLENIYOR", "HAVALE")

    assert "Kalan: 600,00 TL" in message(pay(teknik, item, "600.01"), 409)

    done = pay(teknik, item, 600).json()
    assert (done["payment_state"], done["payment_status"]) == ("ODENDI", "ODENDI")
    assert done["remaining_amount"] == "0.00"
    assert [row["amount"] for row in done["payments"]] == ["600.00", "400.00"]
    assert "zaten alınmış" in message(pay(teknik, item, 1), 409)
    assert notices(db_session, member) == [
        "Ödemeniz alındı: 400,00 TL (Havale). Kalan: 600,00 TL.",
        "Ödemeniz alındı: 600,00 TL (Nakit). Borcunuz kalmadı.",
    ]


def test_wrong_payments_are_refused(teknik, db_session):
    item = priced(db_session)
    tomorrow = (datetime.now(UTC) + DAY).isoformat()

    assert pay(teknik, item, 0).status_code == 400
    assert pay(teknik, item, "1.005").status_code == 400
    assert pay(teknik, item, 10, "CEK").status_code == 400
    assert pay(teknik, item, 10, paid_at=tomorrow).status_code == 400
    assert pay(teknik, item, 10, paid_at="2027-01-02T10:00:00").status_code == 400  # no zone
    assert "fiyatı yok" in message(pay(teknik, make_subscription(db_session), 10), 409)
    marked = teknik.post(f"{URL}/{item.subscription_id}/mark-paid")
    assert "tutarıyla kaydedin" in message(marked, 409)
    assert (
        teknik.post(f"{URL}/999999/payments", json={"amount": "1", "method": "KART"}).status_code
        == 404
    )


@pytest.mark.parametrize("role", [RoleName.DEPO_SORUMLUSU, RoleName.UYE])
def test_other_roles_are_refused(client_as, db_session, role):
    client, item = client_as(role), priced(db_session)
    url = f"{URL}/{item.subscription_id}"

    assert pay(client, item, 10).status_code == 403
    for method, path, body in (
        ("GET", OVERVIEW, None),
        ("GET", f"{OVERVIEW}/summary", None),
        ("GET", f"{HISTORY}?subscription_id={item.subscription_id}", None),
        ("GET", "/api/v1/reports/payments/export?format=pdf", None),
        ("GET", "/api/v1/reports/collections", None),
        ("GET", "/api/v1/reports/collections/export?format=pdf", None),
        ("PATCH", f"{url}/price", {"custom_price": "1"}),
        ("POST", f"{url}/notes", {"note": "x"}),
        ("POST", f"{url}/close", {"reason": "x"}),
    ):
        assert client.request(method, path, json=body).status_code == 403, path


# --- Correcting -----------------------------------------------------------------------------------


def correct(client, item, payment_id, amount, reason="Yanlış tutar yazıldı"):
    return client.post(
        f"{URL}/{item.subscription_id}/payments/{payment_id}/correction",
        json={"correct_amount": str(amount), "reason": reason},
    )


def test_only_yonetici_corrects_and_a_reason_is_required(teknik, yonetici, db_session):
    item = priced(db_session)
    paid_at = (datetime.now(UTC) - DAY).isoformat()
    payment_id = pay(teknik, item, 1000, "KART", paid_at=paid_at).json()["payments"][0][
        "payment_id"
    ]

    assert correct(teknik, item, payment_id, 500).status_code == 403
    assert correct(yonetici, item, payment_id, 500, "  ").status_code == 400
    assert correct(yonetici, item, payment_id, 1000).status_code == 400  # not less

    fixed = correct(yonetici, item, payment_id, 500).json()

    correction, original = fixed["payments"]
    assert (correction["amount"], correction["correction_of"]) == ("-500.00", payment_id)
    assert (original["amount"], original["net_amount"]) == ("1000.00", "500.00")  # untouched
    assert correction["paid_at"] == original["paid_at"]  # the total of that day becomes right
    assert (fixed["payment_status"], fixed["payment_state"]) == ("ODEME_BEKLENIYOR", "KISMI")
    assert (fixed["paid_at"], fixed["remaining_amount"]) == (None, "500.00")

    assert "düzeltilemez" in message(correct(yonetici, item, correction["payment_id"], 0), 409)
    assert correct(yonetici, item, payment_id, 0).json()["paid_total"] == "0.00"
    assert correct(yonetici, priced(db_session), payment_id, 0).status_code == 404
    audit = select(AuditLog.details).where(AuditLog.action == "SUBSCRIPTION_PAYMENT_CORRECTED")
    first = db_session.scalars(audit.order_by(AuditLog.audit_id)).first()
    assert (first["old"], first["new"], first["reason"]) == (
        "1000.00",
        "500",
        "Yanlış tutar yazıldı",
    )


# --- Late -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(("days_ago", "state"), [(3, "ODEME_BEKLENIYOR"), (4, "GECIKTI")])
def test_late_after_three_days(teknik, db_session, days_ago, state):
    item = priced(db_session, days_ago=days_ago)

    assert teknik.get(f"{URL}/{item.subscription_id}").json()["payment_state"] == state


def test_the_member_hears_once_that_the_payment_is_late(teknik, db_session):
    member = make_member(db_session)
    item = priced(db_session, member, days_ago=10)
    pay(teknik, item, 600)
    others = [
        priced(db_session, days_ago=3),
        make_subscription(db_session, starts_on=today_local() - DAY * 9),
    ]
    closed = priced(db_session, days_ago=10, status=SubscriptionStatus.KAPANDI, closed_at=utc_now())

    assert jobs.notify_late_payments(db_session) == 1
    assert jobs.notify_late_payments(db_session) == 0

    assert notices(db_session, member)[1:] == ["Aboneliğinizin ödemesi gecikti, kalan 400,00 TL."]
    for other in (*others, closed):
        owner = db_session.get(Subscription, other.subscription_id).member_user_id
        assert not db_session.scalars(
            select(Notification).where(Notification.user_id == owner)
        ).all()


# --- Ödemeler page --------------------------------------------------------------------------------


def test_the_page_lists_late_ones_first_with_totals_and_filters(teknik, yonetici, db_session):
    before = teknik.get(f"{OVERVIEW}/summary").json()
    burak = make_member(db_session, full_name="Burak Ödeme", phone="0532 999 11 22")
    late = priced(db_session, burak, days_ago=10)
    later = priced(db_session, days_ago=5)
    waiting = priced(db_session)
    partly = priced(db_session, days_ago=1)
    paid = priced(db_session)
    closed = priced(db_session, days_ago=20, status=SubscriptionStatus.KAPANDI, closed_at=utc_now())
    pay(teknik, partly, 300)
    payment = pay(teknik, paid, 1000, "KART").json()["payments"][0]
    correct(yonetici, late, payment["payment_id"], 0)  # another subscription: 404, no effect

    def ids(query: str = "") -> list[int]:
        rows = teknik.get(f"{OVERVIEW}?{query}").json()["items"]
        return [row["subscription_id"] for row in rows]

    keys = [item.subscription_id for item in (late, later, partly, waiting, paid, closed)]
    assert [key for key in ids("page_size=100") if key in keys] == keys
    assert ids("q=Burak Ödeme") == ids("q=999 11") == [late.subscription_id]
    assert ids(f"q={burak.email}") == [late.subscription_id]
    assert set(ids("state=GECIKTI")) == {late.subscription_id, later.subscription_id, keys[5]}
    assert ids("state=KISMI") == [partly.subscription_id]
    assert ids("state=ODENDI") == [paid.subscription_id]
    assert ids("state=ODEME_BEKLENIYOR") == [waiting.subscription_id]
    assert set(ids("state=ODENMEDI")) == set(keys[:4])
    assert ids(f"plan_id={late.plan_id + 1}") == []
    day = (today_local() - DAY * 5).isoformat()
    assert ids(f"starts_from={day}&starts_to={day}") == [later.subscription_id]
    assert teknik.get(f"{OVERVIEW}?starts_from=2027-02-01&starts_to=2027-01-01").status_code == 400

    row = teknik.get(f"{OVERVIEW}?q=Burak Ödeme").json()["items"][0]
    assert (row["days_since_start"], row["days_late"], row["remaining_amount"]) == (
        10,
        7,
        "1000.00",
    )
    after = teknik.get(f"{OVERVIEW}/summary").json()
    grew = {key: Decimal(str(after[key])) - Decimal(str(before[key])) for key in after}
    assert grew == {
        "collected_today": 1300,
        "collected_month": 1300,
        "outstanding_total": 3700,
        "late_count": 3,  # late, later and the closed one
    }


def test_today_and_the_month_follow_istanbul(teknik, db_session):
    item = priced(db_session, starts_on=today_local() - DAY * 400)
    # 31.03 20:59 UTC is still March in Istanbul, 21:00 UTC is April.
    for amount, paid_at in ((100, "2026-03-31T20:59:59Z"), (30, "2026-03-31T21:00:00Z")):
        assert pay(teknik, item, amount, paid_at=paid_at).status_code == 201

    from app.modules.subscriptions.payments import service as payments

    with frozen_time(datetime(2026, 3, 31, 12, tzinfo=UTC)):
        march = payments.payment_summary(db_session)
    with frozen_time(datetime(2026, 4, 1, 12, tzinfo=UTC)):
        april = payments.payment_summary(db_session)
    assert (march.collected_today, march.collected_month) == (100, 100)
    assert (april.collected_today, april.collected_month) == (30, 30)


@pytest.mark.parametrize("path", [OVERVIEW, f"{OVERVIEW}/summary"])
def test_the_live_page_does_not_extend_the_session(teknik, path):
    assert "set-cookie" in teknik.get(URL).headers
    assert "set-cookie" not in teknik.get(path).headers


@pytest.mark.parametrize("file_format", ["pdf", "xlsx"])
def test_the_export(teknik, db_session, file_format):
    priced(db_session, make_member(db_session, full_name="Çiğdem Şahin"), days_ago=10)

    response = teknik.get(
        f"/api/v1/reports/payments/export?format={file_format}&state=GECIKTI&q=Çiğdem"
    )

    assert response.status_code == 200, response.text
    assert f"odemeler-{today_local()}.{file_format}" in response.headers["content-disposition"]
    if file_format == "xlsx":
        from io import BytesIO

        from openpyxl import load_workbook

        rows = list(load_workbook(BytesIO(response.content)).active.values)
        row = next(row for row in rows if row[0] == "Çiğdem Şahin")
        assert (row[2], row[5], row[7], row[8]) == ("Sınırsız Aylık", 1000, 1000, "Gecikti")


# --- Monthly collections (#182) -------------------------------------------------------------------


def test_the_monthly_collections(teknik, yonetici, db_session):
    from io import BytesIO

    from openpyxl import load_workbook

    from app.modules.subscriptions.payments import service as payments

    url = "/api/v1/reports/collections"
    old = priced(db_session, starts_on=date(2026, 3, 30))
    new = priced(db_session, starts_on=date(2026, 4, 1))
    closed = priced(db_session, starts_on=date(2026, 4, 1), status=SubscriptionStatus.KAPANDI)
    # 31 March 23:30 and 1 April 00:30 in Istanbul are both 31 March in UTC
    first = pay(teknik, old, 100, paid_at="2026-03-31T23:30:00+03:00")
    pay(teknik, old, 200, "KART", paid_at="2026-04-01T00:30:00+03:00")
    pay(teknik, new, 50, "HAVALE", paid_at="2026-04-10T10:00:00+03:00")
    paid = first.json()["payments"][0]["payment_id"]
    assert correct(yonetici, old, paid, 60).status_code < 300  # counts in March
    assert closed.price  # owes nothing any more

    body = teknik.get(url).json()

    rows = {row.pop("month"): row for row in body["items"]}
    assert list(rows) == ["2026-04-01", "2026-03-01"]
    assert rows["2026-03-01"] == {
        "cash": "60.00",
        "card": "0.00",
        "transfer": "0.00",
        "collected": "60.00",
        "outstanding": "740.00",
    }
    assert rows["2026-04-01"] == {
        "cash": "0.00",
        "card": "200.00",
        "transfer": "50.00",
        "collected": "250.00",
        "outstanding": "950.00",
    }
    # the same debt as on the Ödemeler cards
    assert payments.payment_summary(db_session).outstanding_total == 740 + 950

    file = teknik.get(f"{url}/export?format=xlsx")
    assert f"tahsilat-{today_local()}.xlsx" in file.headers["content-disposition"]
    sheet = list(load_workbook(BytesIO(file.content)).active.values)
    assert ("Mart 2026", 60, 0, 0, 60, 740) in sheet
    assert ("Toplam", 60, 200, 50, 310, 1690) in sheet
    assert teknik.get(f"{url}/export?format=pdf").content.startswith(b"%PDF")


def test_no_payments_gives_an_empty_report(teknik):
    url = "/api/v1/reports/collections"
    assert teknik.get(url).json()["total"] == 0
    assert teknik.get(f"{url}/export?format=pdf").status_code == 200


# --- Editing --------------------------------------------------------------------------------------


def edit(client, item, **values):
    return client.patch(f"{URL}/{item.subscription_id}/price", json=values)


def test_the_price_can_change_but_not_below_what_was_paid(teknik, db_session):
    item = priced(db_session)
    pay(teknik, item, 800)

    assert "800,00 TL" in message(edit(teknik, item, custom_price="799"), 409)
    done = edit(teknik, item, discount_percent="20", price_reason="Pazarlık").json()

    assert (done["price"], done["payment_state"]) == ("800.00", "ODENDI")
    back = edit(teknik, item, discount_percent=None).json()
    assert (back["price"], back["payment_state"], back["remaining_amount"]) == (
        "1000.00",
        "KISMI",
        "200.00",
    )
    assert edit(teknik, item, discount_percent="5", custom_price="5").status_code == 400


def test_an_old_subscription_gets_a_price_once_staff_enter_one(teknik, db_session):
    item = make_subscription(db_session)

    assert edit(teknik, item, discount_percent="10").status_code == 400
    assert edit(teknik, item, custom_price="700").json()["remaining_amount"] == "700.00"

    marked = make_subscription(db_session)
    teknik.post(f"{URL}/{marked.subscription_id}/mark-paid")
    assert edit(teknik, marked, custom_price="700").status_code == 409


def test_notes_are_kept_in_order(teknik, db_session):
    item = priced(db_session)
    url = f"{URL}/{item.subscription_id}/notes"
    teknik.post(url, json={"note": "Birinci"})

    shown = teknik.post(url, json={"note": "  İkinci  "}).json()

    assert [note["note"] for note in shown["notes"]] == ["İkinci", "Birinci"]
    assert teknik.post(url, json={"note": " "}).status_code == 400
    assert teknik.post(f"{URL}/999999/notes", json={"note": "x"}).status_code == 404


def test_yonetici_closes_early_and_only_future_hours_are_released(teknik, yonetici, db_session):
    area = make_facility(db_session)
    item = priced(
        db_session,
        plan="Sabit Saat (haftalık)",
        days_ago=8,
        facility_id=area.facility_id,
        fixed_weekday=0,
        fixed_start_time=time(18),
    )
    rows = []
    for days in (-7, 7):
        starts_at, ends_at = slot_utc(today_local() + DAY * days, time(18))
        rows.append(
            make_reservation(
                db_session,
                area,
                subscription_id=item.subscription_id,
                starts_at=starts_at,
                ends_at=ends_at,
            )
        )
    url = f"{URL}/{item.subscription_id}/close"

    assert teknik.post(url, json={"reason": "Taşındı"}).status_code == 403
    assert yonetici.post(url, json={"reason": " "}).status_code == 400
    assert yonetici.post(url, json={"reason": "Üye taşındı"}).json()["status"] == "KAPANDI"

    db_session.expire_all()
    assert [row.status for row in rows] == [ReservationStatus.AKTIF, ReservationStatus.IPTAL]
    told = db_session.scalars(
        select(Notification).where(Notification.user_id == item.member_user_id)
    ).all()
    assert [(row.title, "Üye taşındı" in row.message) for row in told] == [
        ("Aboneliğiniz kapandı", False)  # the reason is for staff only
    ]
    assert "zaten kapanmış" in message(yonetici.post(url, json={"reason": "x"}), 409)
    assert texts(yonetici, f"subscription_id={item.subscription_id}")[0] == (
        "Abonelik sonlandırıldı (Üye taşındı)"
    )


# --- Renewal price --------------------------------------------------------------------------------


def renew(client, item) -> int:
    response = client.post(f"{URL}/{item.subscription_id}/renewal")
    assert response.status_code == 201, response.text
    return response.json()["subscription_id"]


@pytest.mark.parametrize("by_staff", [False, True])
def test_the_renewal_price_is_used_once(client_as, teknik, db_session, by_staff):
    member = make_member(db_session)
    own = client_as(user=member)
    item = priced(db_session, member, days_ago=27, discount_percent=Decimal(50), price=Decimal(500))
    url = f"{URL}/{item.subscription_id}"
    assert teknik.get(url).json()["next_period"]["price"] == "1000.00"  # the discount is not kept

    edited = edit(teknik, item, renewal_discount_percent="25").json()
    assert (edited["price"], edited["next_period"]["price"]) == ("500.00", "750.00")
    mine = own.get("/api/v1/me/subscriptions").json()["subscriptions"][0]
    assert mine["next_period"]["price"] == "750.00"

    renewed = teknik.get(f"{URL}/{renew(teknik if by_staff else own, item)}").json()

    start = item.ends_on + DAY
    assert (renewed["starts_on"], renewed["ends_on"]) == (str(start), str(month_end(start)))
    assert (renewed["plan_name"], renewed["price"]) == ("Sınırsız Aylık", "750.00")
    assert renewed["renewal_discount_percent"] is None
    assert renewed["next_period"]["price"] == "1000.00"
    assert renewed["payment_state"] == "ODEME_BEKLENIYOR"
    assert "Ödenecek tutar: 750,00 TL." in notices(db_session, member)[-1]
    assert "yeni abonelikten" in message(edit(teknik, item, renewal_price="1"), 409)


def test_a_renewal_costs_what_the_plan_costs_today(client_as, teknik, db_session):
    member = make_member(db_session)
    item = priced(db_session, member, plan="Paket 8 Saat", days_ago=27)
    teknik.patch(
        f"/api/v1/subscription-plans/{item.plan_id}",
        json={"price": "650.00", "package_hours": 10, "is_active": False},
    )

    renewed = teknik.get(f"{URL}/{renew(client_as(user=member), item)}").json()

    assert (renewed["price"], renewed["package_hours"]) == ("650.00", 10)
    assert teknik.get(f"{URL}/{item.subscription_id}").json()["price"] == "600.00"


# --- History and the member -----------------------------------------------------------------------


def test_the_history_tells_everything_and_the_member_sees_less(
    client_as, teknik, yonetici, db_session
):
    member = make_member(db_session)
    today = today_local()
    created = teknik.post(
        URL,
        json={
            "member_user_id": member.user_id,
            "subscription_type": "PAKET",
            "package_hours": 8,
            "plan_id": priced(db_session, plan="Paket 8 Saat").plan_id,
            "starts_on": str(today - DAY * 27),
            "ends_on": str(month_end(today - DAY * 27)),
            "discount_percent": "10",
            "price_reason": "Öğrenci",
        },
    ).json()
    item = db_session.get(Subscription, created["subscription_id"])
    url = f"{URL}/{item.subscription_id}"
    area = make_facility(db_session, name="Tenis 1")
    starts_at, _ = slot_utc(today + DAY, time(18))
    booking = make_reservation(db_session, area, member=member, starts_at=starts_at)
    hours = {"pool": CreditPool.PAKET, "subscription_id": item.subscription_id}
    used, back = CreditMovementType.KULLANIM, CreditMovementType.IADE
    for kind, count in ((used, -1), (back, 1)):
        make_credit_movement(
            db_session,
            member,
            **hours,
            movement_type=kind,
            hours=count,
            reservation_id=booking.reservation_id,
            created_at=utc_now(),
        )
    make_credit_movement(db_session, member, note="Tenis 1 kapandı", created_at=utc_now())
    payment = pay(teknik, item, 500, note="Zarf içinde").json()["payments"][0]["payment_id"]
    correct(yonetici, item, payment, 0, "Yanlış üye")
    edit(teknik, item, custom_price="500", price_reason="Anlaşma")
    edit(teknik, item, renewal_price="550")
    teknik.post(f"{url}/notes", json={"note": "Arandı"})
    jobs.notify_expiring(db_session)
    jobs.notify_late_payments(db_session)
    db_session.commit()
    renew(client_as(user=member), item)

    place = f"Tenis 1, {format_date(today + DAY)} 18:00"
    query = f"subscription_id={item.subscription_id}&page_size=100"
    assert set(texts(yonetici, query)) == {
        "Paket 8 Saat aboneliği tanımlandı (liste 600,00 TL, %10 indirim, 540,00 TL, Öğrenci)",
        "8 saat paket tanımlandı",
        f"1 saat kullanıldı ({place})",
        f"1 saat iade edildi ({place})",
        "Ödeme alındı: 500,00 TL (Nakit), Zarf içinde",
        "Ödeme düzeltildi: −500,00 TL, Yanlış üye",
        "Fiyat değişti: 540,00 TL → 500,00 TL (Anlaşma)",
        "Yenileme fiyatı: 550,00 TL",
        "Not eklendi: Arandı",
        "Yenileme hatırlatması gönderildi",
        "Ödeme gecikti, kalan 500,00 TL",
        "Yenileme alındı, yeni dönem hazırlandı",
    }
    assert texts(teknik, f"{query}&kind=NOT") == ["Not eklendi: Arandı"]
    assert len(texts(teknik, f"{query}&kind=ODEME")) == 3
    whole = texts(teknik, f"member_user_id={member.user_id}&page_size=100")
    assert "1 saat telafi hakkı (Tenis 1 kapandı)" in whole
    assert texts(teknik, f"member_user_id={member.user_id}&page_size=5&page=2") == whole[5:10]
    assert teknik.get(HISTORY).status_code == 400
    assert teknik.get(f"{HISTORY}?subscription_id=999999").status_code == 404

    own = client_as(user=member).get("/api/v1/me/subscription-history?page_size=100").json()
    shown = [event["text"] for event in own["items"]]
    assert "Ödeme alındı: 500,00 TL (Nakit)" in shown
    assert {event["actor"] for event in own["items"]} == {None}
    for secret in ("Arandı", "Öğrenci", "Anlaşma", "Yanlış üye", "Zarf"):
        assert not any(secret in text for text in shown), secret


def test_the_grace_period_is_in_the_history(teknik, db_session):
    item = priced(db_session, days_ago=33, ends_on=today_local() - DAY)

    assert texts(teknik, f"subscription_id={item.subscription_id}")[0] == "Ek süre başladı"


def test_the_member_sees_only_their_own_money(client_as, teknik, db_session):
    member, other = make_member(db_session), make_member(db_session)
    item = priced(db_session, member, discount_percent=Decimal(10), price=Decimal(900))
    pay(teknik, item, 400, "KART", note="Gizli")
    teknik.post(f"{URL}/{item.subscription_id}/notes", json={"note": "Gizli"})
    pay(teknik, priced(db_session, other), 100)

    response = client_as(user=member).get("/api/v1/me/subscriptions")

    (mine,) = response.json()["subscriptions"]
    assert (mine["plan_name"], mine["list_price"], mine["price"]) == (
        "Sınırsız Aylık",
        "1000.00",
        "900.00",
    )
    assert (mine["paid_total"], mine["remaining_amount"]) == ("400.00", "500.00")
    assert (mine["payment_state"], mine["next_period"]["price"]) == ("KISMI", "1000.00")
    assert [row["amount"] for row in mine["payments"]] == ["400.00"]
    assert "Gizli" not in response.text
    history = client_as(user=other).get("/api/v1/me/subscription-history").json()["items"]
    assert [event["text"] for event in history] == ["Ödeme alındı: 100,00 TL (Nakit)"]
