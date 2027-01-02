"""GET /reports/{report_type}/export - PDF and Excel files of the Raporlar screen (UI-4, FR-41).

Owner: Kusai. The files are read back (openpyxl, the PDF header and its embedded font), the
filters are checked against the rows, and every report is read only and role-checked.
"""

from collections.abc import Callable
from datetime import timedelta
from io import BytesIO

import pytest
from openpyxl import load_workbook
from sqlalchemy.orm import Session

from app.core.models import RoleName
from app.core.time import today_local, utc_now
from app.modules.reports.router import router
from app.modules.reports.service import EXPORT_LIMIT
from tests.clients import ApiClient
from tests.factories import (
    make_assignment,
    make_category,
    make_equipment,
    make_facility,
    make_maintenance_record,
    make_person,
    make_stock_movement,
)

URL = "/api/v1/reports/{}/export"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
Y, D, T = RoleName.YONETICI, RoleName.DEPO_SORUMLUSU, RoleName.TEKNIK_PERSONEL
READERS = {
    "stock-status": {Y, D},
    "stock-movements": {Y, D},
    "equipment-usage": {Y, D},
    "maintenance": {Y, T},
    "reservations": {Y, T},
    "subscriptions": {Y, T},
    "payments": {Y, T},  # the Ödemeler page (#175)
    "collections": {Y, T},  # the Ödemeler page (#175)
}


def sheet_rows(response) -> list[tuple]:
    """The table rows of an exported sheet (after the title, meta lines and header)."""
    rows = list(load_workbook(BytesIO(response.content)).active.iter_rows(values_only=True))
    header = next(index for index, row in enumerate(rows) if row[0] in ("Ürün", "Tarih", "Kişi"))
    return rows[header:]


def meta(response) -> str:
    rows = load_workbook(BytesIO(response.content)).active.iter_rows(values_only=True)
    return " | ".join(str(row[0]) for row in list(rows)[:4] if row[0])


# --- Roles and file format ---------------------------------------------------------------------


@pytest.mark.parametrize("report", list(READERS))
def test_each_report_is_open_to_its_readers_only(report: str, client_as: Callable[..., ApiClient]):
    for role in RoleName:
        response = client_as(role).get(URL.format(report), params={"format": "xlsx"})
        expected = 200 if role in READERS[report] else 403
        assert response.status_code == expected, (report, role)


def test_route_roles_match_the_screen_tabs():
    allowed = {
        route.path.removeprefix("/reports/").removesuffix("/export"): next(
            dependency.call.allowed_roles
            for dependency in route.dependant.dependencies
            if hasattr(dependency.call, "allowed_roles")
        )
        for route in router.routes
    }
    assert allowed == READERS
    assert {method for route in router.routes for method in route.methods} == {"GET"}


def test_anonymous_gets_401(client: ApiClient):
    assert client.get(URL.format("stock-status"), params={"format": "pdf"}).status_code == 401


def test_pdf_download_embeds_the_turkish_font(yonetici_client: ApiClient, db_session: Session):
    make_equipment(db_session, name="Kaleci Eldiveni Çocuk Şişli")

    response = yonetici_client.get(URL.format("stock-status"), params={"format": "pdf"})

    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"] == (
        f'attachment; filename="stok-durumu-{today_local():%Y-%m-%d}.pdf"'
    )
    assert response.content.startswith(b"%PDF-")
    assert b"PlusJakartaSans" in response.content


@pytest.mark.parametrize("value", [None, "csv", "PDF"])
def test_format_is_required_and_only_pdf_or_xlsx(yonetici_client: ApiClient, value):
    params = {} if value is None else {"format": value}
    response = yonetici_client.get(URL.format("stock-status"), params=params)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


# --- Stok Durumu -------------------------------------------------------------------------------


def test_stock_status_lists_stock_minimum_and_status(depo_client: ApiClient, db_session: Session):
    category = make_category(db_session, category_name="Rapor Kaleci")
    make_equipment(db_session, category, name="Eldiven A", stock_qty=1, min_stock=5)
    make_equipment(db_session, category, name="Eldiven B", stock_qty=0, min_stock=2)
    make_equipment(db_session, name="Başka Kategori")

    response = depo_client.get(
        URL.format("stock-status"),
        params={"format": "xlsx", "category_id": category.category_id},
    )

    assert response.headers["content-type"] == XLSX
    rows = sheet_rows(response)
    assert rows[0] == (
        "Ürün",
        "Seri no",
        "Kategori",
        "Stok",
        "Min. stok",
        "Arızalı",
        "Birim",
        "Stok durumu",
        "Durum",
    )
    assert rows[1:] == [
        ("Eldiven A", None, "Rapor Kaleci", 1, 5, 0, "adet", "Düşük Stok", "Aktif"),
        ("Eldiven B", None, "Rapor Kaleci", 0, 2, 0, "adet", "Tükendi", "Aktif"),
    ]
    assert "Kategori: Rapor Kaleci" in meta(response)
    assert "Kayıt: 2" in meta(response)


def test_stock_status_filters_by_stock_state(yonetici_client: ApiClient, db_session: Session):
    category = make_category(db_session)
    make_equipment(db_session, category, name="Az", stock_qty=1, min_stock=5)
    make_equipment(db_session, category, name="Bol", stock_qty=9, min_stock=1)

    response = yonetici_client.get(
        URL.format("stock-status"),
        params={"format": "xlsx", "category_id": category.category_id, "stock_state": "DUSUK"},
    )

    assert [row[0] for row in sheet_rows(response)[1:]] == ["Az"]
    assert "Stok durumu: Düşük Stok" in meta(response)


# --- Stok Hareketleri --------------------------------------------------------------------------


def test_stock_movements_sign_like_the_stock_screen(
    yonetici_client: ApiClient, db_session: Session
):
    product = make_equipment(db_session, name="Rapor Topu")
    now = utc_now()
    make_stock_movement(db_session, product, quantity=10, note="=1+1", movement_date=now)
    make_stock_movement(db_session, product, movement_type="CIKIS", quantity=3, movement_date=now)
    make_stock_movement(db_session, product, movement_type="ARIZA", quantity=2, movement_date=now)

    response = yonetici_client.get(
        URL.format("stock-movements"),
        params={"format": "xlsx", "equipment_id": product.equipment_id},
    )

    rows = sheet_rows(response)
    assert rows[0] == ("Tarih", "Ürün", "Hareket türü", "Miktar", "Kullanıcı", "Not")
    quantities = {row[2]: row[3] for row in rows[1:]}
    assert quantities == {"Giriş": "+10 adet", "Çıkış": "-3 adet", "Arızaya Ayrıldı": "2 adet"}
    # A note is never turned into a formula.
    book = load_workbook(BytesIO(response.content)).active
    note = next(cell for row in book.iter_rows() for cell in row if cell.value == "=1+1")
    assert note.data_type == "s"
    assert "Ürün: Rapor Topu" in meta(response)


def test_stock_movements_filter_by_type_and_date(yonetici_client: ApiClient, db_session: Session):
    product = make_equipment(db_session)
    make_stock_movement(db_session, product, movement_date=utc_now() - timedelta(days=30))
    make_stock_movement(db_session, product, movement_date=utc_now())
    make_stock_movement(db_session, product, movement_type="CIKIS", movement_date=utc_now())
    today = today_local()

    response = yonetici_client.get(
        URL.format("stock-movements"),
        params={
            "format": "xlsx",
            "equipment_id": product.equipment_id,
            "movement_type": "GIRIS",
            "date_from": (today - timedelta(days=1)).isoformat(),
            "date_to": today.isoformat(),
        },
    )

    assert len(sheet_rows(response)) == 2  # header + the one GIRIS of today
    assert "Hareket türü: Giriş" in meta(response)
    assert f"Tarih: {today - timedelta(days=1):%d.%m.%Y} – {today:%d.%m.%Y}" in meta(response)


@pytest.mark.parametrize("report", ["stock-movements", "equipment-usage", "maintenance"])
def test_a_backwards_date_range_is_rejected(report: str, yonetici_client: ApiClient):
    response = yonetici_client.get(
        URL.format(report),
        params={"format": "pdf", "date_from": "2026-12-10", "date_to": "2026-12-01"},
    )
    assert response.status_code == 400
    assert response.json()["error"]["details"]["fields"]["date_from"] == (
        "Başlangıç tarihi bitiş tarihinden sonra olamaz."
    )


def test_an_unknown_product_is_404(yonetici_client: ApiClient):
    response = yonetici_client.get(
        URL.format("stock-movements"), params={"format": "pdf", "equipment_id": 999999}
    )
    assert response.status_code == 404


# --- Zimmetler ---------------------------------------------------------------------------------


def test_equipment_usage_by_person_and_status(depo_client: ApiClient, db_session: Session):
    person = make_person(db_session, full_name="Rapor Sporcusu")
    product = make_equipment(db_session, name="Rapor Kramponu")
    make_assignment(db_session, product, person, quantity=2)
    make_assignment(db_session, product, person, status="KAPANDI", returned_qty=1)
    make_assignment(db_session, product)  # someone else

    response = depo_client.get(
        URL.format("equipment-usage"),
        params={"format": "xlsx", "person_id": person.person_id, "status": "ACIK"},
    )

    rows = sheet_rows(response)
    assert rows[0][:5] == ("Kişi", "Ürün", "Seri no", "Miktar", "Açık")
    assert len(rows) == 2
    person_name, product_name, _, quantity, open_qty, issued, due, returned, status = rows[1]
    assert (person_name, product_name, quantity, open_qty, status) == (
        "Rapor Sporcusu",
        "Rapor Kramponu",
        2,
        2,
        "Aktif",
    )
    assert issued.date() == today_local()
    assert due.date() == today_local() + timedelta(days=7)
    assert returned is None
    assert "Kişi: Rapor Sporcusu" in meta(response)
    assert "Durum: Aktif" in meta(response)


# --- Bakım -------------------------------------------------------------------------------------


def test_maintenance_by_facility(teknik_client: ApiClient, db_session: Session):
    facility = make_facility(db_session, name="Rapor Sahası")
    make_maintenance_record(db_session, facility, duration_min=45, notes="Çim 3 cm")
    make_maintenance_record(db_session)  # another facility

    response = teknik_client.get(
        URL.format("maintenance"), params={"format": "xlsx", "facility_id": facility.facility_id}
    )

    rows = sheet_rows(response)
    assert rows[0] == (
        "Tarih",
        "Saha / Ekipman",
        "Hedef",
        "Bakım türü",
        "Süre (dk)",
        "Yapan",
        "Malzeme",
        "Not",
    )
    assert len(rows) == 2
    assert rows[1][1:5] == ("Rapor Sahası", "Saha", "Biçme", 45)
    assert rows[1][7] == "Çim 3 cm"
    assert "Saha: Rapor Sahası" in meta(response)


def test_an_empty_report_still_downloads(yonetici_client: ApiClient, db_session: Session):
    facility = make_facility(db_session)

    for file_format in ("pdf", "xlsx"):
        response = yonetici_client.get(
            URL.format("maintenance"),
            params={"format": file_format, "facility_id": facility.facility_id},
        )
        assert response.status_code == 200
    assert "Kayıt: 0" in meta(response)


def test_every_page_is_exported(
    yonetici_client: ApiClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
):
    from app.modules.reports import service

    category = make_category(db_session)
    for number in range(5):
        make_equipment(db_session, category, name=f"Sayfa {number}")
    monkeypatch.setattr(service, "MAX_PAGE_SIZE", 2)  # 3 provider pages

    response = yonetici_client.get(
        URL.format("stock-status"), params={"format": "xlsx", "category_id": category.category_id}
    )

    assert [row[0] for row in sheet_rows(response)[1:]] == [f"Sayfa {n}" for n in range(5)]
    assert EXPORT_LIMIT >= 5000
