"""P3-L5 (#129): the Randevular and Abonelikler reports, on the screen and as PDF / Excel."""

from datetime import date, datetime, timedelta
from io import BytesIO

import pytest
from openpyxl import load_workbook

from app.core.models import RoleName
from app.modules.facilities.facilities.models import AreaType
from app.modules.reports import service as reports
from app.modules.reservations.models import ReservationStatus
from app.modules.subscriptions import service as subscriptions
from tests.factories import make_facility, make_member, make_reservation

URL = "/api/v1/reports/"
HOUR = timedelta(hours=1)
# 23:00 on 5 January in Istanbul; the next one is already 6 January there.
LATE = datetime(2027, 1, 5, 20)
NEXT_DAY = datetime(2027, 1, 5, 21)
DESK = {RoleName.YONETICI, RoleName.TEKNIK_PERSONEL}


@pytest.fixture
def booked(db_session):
    """Two areas, three reservations."""
    tennis = make_facility(db_session, name="Tenis Kortu 1", area_type=AreaType.TENIS)
    hall = make_facility(db_session, name="Basketbol Salonu", area_type=AreaType.BASKETBOL)
    elif_, can = (make_member(db_session, full_name=name) for name in ("Elif Şahin", "Can Öztürk"))

    def book(area, member, start, status):
        make_reservation(
            db_session, area, member, starts_at=start, ends_at=start + HOUR, status=status
        )

    book(tennis, can, NEXT_DAY, ReservationStatus.GELMEDI)
    book(tennis, elif_, LATE, ReservationStatus.AKTIF)
    book(hall, elif_, LATE, ReservationStatus.IPTAL)
    return {"tennis": tennis.facility_id, "hall": hall.facility_id}


@pytest.fixture
def held(db_session, monkeypatch):
    """list_for_report is a stub until P3-L1: these rows, and the filters it was asked with."""
    pitch = make_facility(db_session, name="Halı Saha 1", area_type=AreaType.HALI_SAHA)

    def row(number, name, kind, state, payment, facility_id=None, remaining=None):
        return subscriptions.SubscriptionReportRow(
            subscription_id=number,
            member_name=name,
            subscription_type=subscriptions.SubscriptionType(kind),
            facility_id=facility_id,
            starts_on=date(2027, 1, 1),
            ends_on=date(2027, 1, 30 + number % 2),
            remaining_hours=remaining,
            state=subscriptions.SubscriptionState(state),
            payment_status=subscriptions.PaymentStatus(payment),
        )

    rows = [
        row(1, "Elif Şahin", "SABIT_SAAT", "AKTIF", "ODENDI", pitch.facility_id),
        row(2, "Can Öztürk", "PAKET", "EK_SURE", "ODEME_BEKLENIYOR", remaining=0),
    ]
    asked = []

    def serve(_session, filters):
        asked.append(filters)
        return rows

    monkeypatch.setattr(subscriptions, "list_for_report", serve)
    return asked


def sheet(response) -> tuple[str, list[tuple]]:
    """The title and filter lines, and the table with its header."""
    assert response.status_code == 200, response.text
    rows = list(load_workbook(BytesIO(response.content)).active.iter_rows(values_only=True))
    start = next(index for index, row in enumerate(rows) if row[1] is not None)
    return " | ".join(str(row[0]) for row in rows[:start] if row[0]), rows[start:]


# --- Roles ------------------------------------------------------------------------------------


@pytest.mark.parametrize("role", list(RoleName))
@pytest.mark.parametrize("report", ["reservations", "subscriptions"])
def test_only_yonetici_and_teknik_read_them(client_as, report, role):
    client = client_as(role)
    expected = 200 if role in DESK else 403

    assert client.get(URL + report).status_code == expected
    for file_format in ("pdf", "xlsx"):
        response = client.get(f"{URL}{report}/export", params={"format": file_format})
        assert response.status_code == expected


# --- Randevular -------------------------------------------------------------------------------


def test_reservations_on_the_screen_earliest_first(teknik_client, booked):
    body = teknik_client.get(URL + "reservations", params={"page_size": 2}).json()

    assert (body["total"], len(body["items"])) == (3, 2)
    last = teknik_client.get(URL + "reservations", params={"page_size": 2, "page": 2}).json()
    [item] = last["items"]
    assert item.pop("reservation_id") > 0
    assert item == {
        "facility_name": "Tenis Kortu 1",
        "member_name": "Can Öztürk",
        "starts_at": "2027-01-05T21:00:00Z",
        "ends_at": "2027-01-05T22:00:00Z",
        "status": "GELMEDI",
    }


@pytest.mark.parametrize(
    ("area", "params", "expected", "line"),
    [
        ("hall", {}, [("Basketbol Salonu", "Elif Şahin")], "Alan: Basketbol Salonu"),
        # Local days: 21:00 UTC is already the next day in Istanbul.
        (
            None,
            {"date_from": "2027-01-06", "date_to": "2027-01-06"},
            [("Tenis Kortu 1", "Can Öztürk")],
            "Tarih: 06.01.2027 – 06.01.2027",
        ),
        (None, {"status": "AKTIF"}, [("Tenis Kortu 1", "Elif Şahin")], "Durum: Aktif"),
        ("hall", {"status": "AKTIF"}, [], "Alan: Basketbol Salonu · Durum: Aktif"),
    ],
)
def test_reservation_filters_on_the_screen_and_in_the_file(
    yonetici_client, booked, area, params, expected, line
):
    if area:
        params = params | {"facility_id": booked[area]}

    items = yonetici_client.get(URL + "reservations", params=params).json()["items"]
    response = yonetici_client.get(URL + "reservations/export", params=params | {"format": "xlsx"})

    assert [(item["facility_name"], item["member_name"]) for item in items] == expected
    assert line in str(
        list(load_workbook(BytesIO(response.content)).active.iter_rows(values_only=True))
    )
    if expected:
        assert [row[:2] for row in sheet(response)[1][1:]] == expected


def test_the_reservation_file_shows_local_time(teknik_client, booked):
    response = teknik_client.get(
        URL + "reservations/export", params={"format": "xlsx", "status": "AKTIF"}
    )

    head, rows = sheet(response)
    assert "STETS · Randevu Raporu" in head
    assert rows == [
        ("Alan", "Üye", "Başlangıç", "Bitiş", "Durum"),
        (
            "Tenis Kortu 1",
            "Elif Şahin",
            datetime(2027, 1, 5, 23),
            datetime(2027, 1, 6),
            "Aktif",
        ),
    ]
    assert 'filename="randevular-' in response.headers["content-disposition"]


@pytest.mark.parametrize("path", ["reservations", "reservations/export"])
def test_wrong_reservation_filters(yonetici_client, path):
    for params, field in (
        ({"date_from": "2027-01-06", "date_to": "2027-01-05"}, "date_from"),
        ({"status": "YOK"}, "status"),
    ):
        response = yonetici_client.get(URL + path, params=params | {"format": "pdf"})
        assert response.status_code == 400
        assert field in response.json()["error"]["details"]["fields"]


def test_a_long_reservation_file_is_cut_and_says_so(yonetici_client, booked, monkeypatch):
    monkeypatch.setattr(reports, "EXPORT_LIMIT", 2)

    head, rows = sheet(yonetici_client.get(URL + "reservations/export", params={"format": "xlsx"}))

    assert len(rows) == 3  # the header and two reservations
    assert "toplam 3" in head


# --- Abonelikler ------------------------------------------------------------------------------


def test_subscriptions_on_the_screen(teknik_client, held):
    body = teknik_client.get(URL + "subscriptions", params={"page_size": 1}).json()

    assert body == {
        "items": [
            {
                "subscription_id": 1,
                "member_name": "Elif Şahin",
                "subscription_type": "SABIT_SAAT",
                "facility_name": "Halı Saha 1",
                "starts_on": "2027-01-01",
                "ends_on": "2027-01-31",
                "remaining_hours": None,
                "state": "AKTIF",
                "payment_status": "ODENDI",
            }
        ],
        "total": 2,
        "page": 1,
        "page_size": 1,
    }


def test_the_subscription_file_and_its_filters(yonetici_client, held):
    params = {
        "subscription_type": "PAKET",
        "state": "EK_SURE",
        "payment_status": "ODEME_BEKLENIYOR",
    }
    period = {"ends_from": date(2027, 1, 1), "ends_to": date(2027, 1, 31)}
    params |= {name: day.isoformat() for name, day in period.items()}

    yonetici_client.get(URL + "subscriptions", params=params)
    response = yonetici_client.get(URL + "subscriptions/export", params=params | {"format": "xlsx"})

    assert held == [subscriptions.SubscriptionReportFilters(**params | period)] * 2
    head, rows = sheet(response)
    assert "Tür: Paket · Durum: Ek sürede · Ödeme: Ödeme bekleniyor" in head
    assert "Bitiş tarihi: 01.01.2027 – 31.01.2027" in head
    start = datetime(2027, 1, 1)
    assert rows == [
        ("Üye", "Tür", "Alan", "Başlangıç", "Bitiş", "Kalan saat", "Durum", "Ödeme"),
        (
            *("Elif Şahin", "Sabit Saat", "Halı Saha 1", start, datetime(2027, 1, 31)),
            *(None, "Aktif", "Ödendi"),
        ),
        (
            *("Can Öztürk", "Paket", None, start, datetime(2027, 1, 30)),
            *(0, "Ek sürede", "Ödeme bekleniyor"),
        ),
    ]


@pytest.mark.parametrize("path", ["subscriptions", "subscriptions/export"])
def test_a_backwards_end_date_range_is_refused(yonetici_client, held, path):
    response = yonetici_client.get(
        URL + path, params={"ends_from": "2027-01-31", "ends_to": "2027-01-01", "format": "pdf"}
    )

    assert response.status_code == 400
    assert response.json()["error"]["details"]["fields"] == {"ends_from": reports.DATE_RANGE}
    assert held == []


@pytest.mark.parametrize(
    ("params", "line"),
    [
        ({"ends_from": "2027-01-10"}, "Bitiş tarihi: 10.01.2027 ve sonrası"),
        ({"ends_to": "2027-01-10"}, "Bitiş tarihi: 10.01.2027 ve öncesi"),
    ],
)
def test_one_end_date_is_enough(yonetici_client, held, params, line):
    head, _ = sheet(
        yonetici_client.get(URL + "subscriptions/export", params=params | {"format": "xlsx"})
    )

    assert line in head


@pytest.mark.parametrize("name", ["subscription_type", "state", "payment_status", "ends_from"])
def test_wrong_subscription_filters(yonetici_client, name):
    response = yonetici_client.get(URL + "subscriptions", params={name: "YOK"})

    assert response.status_code == 400


@pytest.mark.parametrize("report", ["reservations", "subscriptions"])
def test_pdf(teknik_client, booked, held, report):
    response = teknik_client.get(f"{URL}{report}/export", params={"format": "pdf"})

    assert response.content.startswith(b"%PDF-")
