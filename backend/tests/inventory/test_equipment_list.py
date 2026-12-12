"""[L6] #14 - Ürün / Stok Listesi: search, filters, paging and sorting (M2-LIN-06, FR-11).

`q` searches the product name or the category name ("Ürün adı veya kategori ara", design
reference 9.3) with the columns' utf8mb4_turkish_ci collation, in SQL (D-27). Filters:
category, stock state (D-17), status, track type - alone and combined. Sort keys per
api-contracts §1.
"""

import pytest

from app.core.models import RoleName
from app.modules.inventory.models import EquipmentStatus
from tests.clients import ApiClient
from tests.factories import make_category, make_equipment

URL = "/api/v1/equipment"


def names(client: ApiClient, **params) -> list[str]:
    response = client.get(URL, params={"page_size": 100, **params})
    assert response.status_code == 200, response.text
    return [item["name"] for item in response.json()["items"]]


# --- AT-FR-11: Turkish case-insensitive search, in SQL ------------------------------------------


@pytest.mark.parametrize(
    ("stored", "query"),
    [
        ("Şort Lacivert", "şort"),  # the FR-11 acceptance example
        ("Atlama İpi", "ipi"),  # İ matches i
        ("ısınma bandı", "ISINMA"),  # ı matches I
        ("Kale Filesi", "FİLESİ"),
        ("Futbol Topu", "OPU"),  # contains, not only prefix
    ],
)
def test_at_fr_11_search_ignores_case_with_turkish_rules(
    depo_client: ApiClient, db_session, stored, query
):
    category = make_category(db_session)
    make_equipment(db_session, category, name=stored)
    make_equipment(db_session, category, name="Başka Ürün")

    assert names(depo_client, q=query, category_id=category.category_id) == [stored]


def test_dotless_and_dotted_i_stay_different_letters(depo_client: ApiClient, db_session):
    # utf8mb4_turkish_ci keeps ı/I and i/İ apart: "kilif" does not find "Kılıf".
    category = make_category(db_session)
    make_equipment(db_session, category, name="Kılıf")

    assert names(depo_client, q="kilif", category_id=category.category_id) == []
    assert names(depo_client, q="KILIF", category_id=category.category_id) == ["Kılıf"]


def test_search_also_matches_the_category_name(depo_client: ApiClient, db_session):
    boots = make_category(db_session, category_name="Kramponlar L6")
    other = make_category(db_session, category_name="Toplar L6")
    make_equipment(db_session, boots, name="Adidas 42")
    make_equipment(db_session, other, name="Futbol Topu L6")

    assert names(depo_client, q="kramponlar l6") == ["Adidas 42"]


def test_search_text_is_not_a_pattern(depo_client: ApiClient, db_session):
    # `%` and `_` are searched as plain characters (autoescape), never as LIKE wildcards.
    category = make_category(db_session)
    make_equipment(db_session, category, name="İndirim %50 Forma")
    make_equipment(db_session, category, name="Forma_A")
    make_equipment(db_session, category, name="Forma B")

    cid = category.category_id
    assert names(depo_client, q="%", category_id=cid) == ["İndirim %50 Forma"]
    assert names(depo_client, q="_", category_id=cid) == ["Forma_A"]


def test_blank_search_lists_everything(depo_client: ApiClient, db_session):
    category = make_category(db_session)
    make_equipment(db_session, category, name="A L6")
    make_equipment(db_session, category, name="B L6")

    assert names(depo_client, q="   ", category_id=category.category_id) == ["A L6", "B L6"]


# --- Filters alone and combined -----------------------------------------------------------------


@pytest.fixture
def stock_rows(db_session):
    """One product per stock state in a fresh category (D-17)."""
    category = make_category(db_session)
    make_equipment(db_session, category, name="Tükenen", stock_qty=0, min_stock=0)
    make_equipment(db_session, category, name="Az Kalan", stock_qty=3, min_stock=3)
    make_equipment(db_session, category, name="Yeterli Olan", stock_qty=9, min_stock=3)
    make_equipment(
        db_session,
        category,
        name="Pasif Az",
        stock_qty=1,
        min_stock=5,
        status=EquipmentStatus.PASIF,
    )
    make_equipment(db_session, category, serial=True, name="Seri Birim", stock_qty=1)
    return category


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        ("TUKENDI", ["Tükenen"]),
        ("DUSUK", ["Az Kalan", "Pasif Az"]),
        ("YETERLI", ["Seri Birim", "Yeterli Olan"]),
    ],
)
def test_stock_state_filter(depo_client: ApiClient, stock_rows, state, expected):
    listed = names(depo_client, category_id=stock_rows.category_id, stock_state=state)

    assert listed == expected


def test_each_listed_row_has_the_filtered_state(depo_client: ApiClient, stock_rows):
    for state in ("TUKENDI", "DUSUK", "YETERLI"):
        items = depo_client.get(
            URL, params={"category_id": stock_rows.category_id, "stock_state": state}
        ).json()["items"]
        assert {item["stock_state"] for item in items} == {state}


def test_filters_combine(depo_client: ApiClient, stock_rows):
    cid = stock_rows.category_id

    assert names(depo_client, category_id=cid, stock_state="DUSUK", status="AKTIF") == ["Az Kalan"]
    assert names(depo_client, category_id=cid, status="PASIF") == ["Pasif Az"]
    assert names(depo_client, category_id=cid, track_type="SERINO") == ["Seri Birim"]
    assert names(depo_client, category_id=cid, q="az", stock_state="DUSUK") == [
        "Az Kalan",
        "Pasif Az",
    ]
    assert names(depo_client, category_id=cid, q="az", stock_state="YETERLI") == []


def test_category_filter_returns_only_that_category(depo_client: ApiClient, db_session):
    # FR-07 acceptance: "Filter by category returns only that category".
    first = make_category(db_session)
    second = make_category(db_session)
    make_equipment(db_session, first, name="Birinci L6")
    make_equipment(db_session, second, name="İkinci L6")

    items = depo_client.get(URL, params={"category_id": first.category_id}).json()["items"]

    assert [item["name"] for item in items] == ["Birinci L6"]
    assert {item["category"]["category_id"] for item in items} == {first.category_id}


# --- Paging and sorting -------------------------------------------------------------------------


def test_paging_totals_follow_the_filters(depo_client: ApiClient, db_session):
    category = make_category(db_session)
    for number in range(5):
        make_equipment(db_session, category, name=f"Koni {number}", stock_qty=0, min_stock=0)
    make_equipment(db_session, category, name="Koni Dolu", stock_qty=9, min_stock=1)
    params = {"category_id": category.category_id, "stock_state": "TUKENDI", "page_size": 2}

    pages = [depo_client.get(URL, params={**params, "page": page}).json() for page in (1, 2, 3)]

    assert [p["total"] for p in pages] == [5, 5, 5]
    assert [len(p["items"]) for p in pages] == [2, 2, 1]
    seen = [item["name"] for p in pages for item in p["items"]]
    assert seen == [f"Koni {number}" for number in range(5)]  # stable order, nothing twice


def test_sorting_by_name_category_and_stock(depo_client: ApiClient, db_session):
    alpha = make_category(db_session, category_name="Aksesuar L6")
    zeta = make_category(db_session, category_name="Tekstil L6")
    make_equipment(db_session, zeta, name="Çorap L6", stock_qty=30)
    make_equipment(db_session, alpha, name="Bileklik L6", stock_qty=5)
    make_equipment(db_session, alpha, name="Düdük L6", stock_qty=12)

    def order(sort: str) -> list[str]:
        return names(depo_client, q="L6", sort=sort)

    # Turkish collation: Ç comes after C and before D.
    assert order("name") == ["Bileklik L6", "Çorap L6", "Düdük L6"]
    assert order("-name") == ["Düdük L6", "Çorap L6", "Bileklik L6"]
    assert order("-stock_qty") == ["Çorap L6", "Düdük L6", "Bileklik L6"]
    assert order("category")[-1] == "Çorap L6"


@pytest.mark.parametrize(
    ("params", "field"),
    [
        ({"sort": "price"}, "sort"),
        ({"stock_state": "AZ"}, "stock_state"),
        ({"status": "SILINDI"}, "status"),
        ({"q": "x" * 121}, "q"),
        ({"category_id": 0}, "category_id"),
    ],
)
def test_invalid_list_parameters_are_400(depo_client: ApiClient, params, field):
    response = depo_client.get(URL, params=params)

    assert response.status_code == 400
    assert field in response.json()["error"]["details"]["fields"]


# --- Roles and the consumers of this endpoint ---------------------------------------------------


@pytest.mark.parametrize("role_client", list(RoleName), indirect=True)
def test_every_role_can_search_the_list(role_client: ApiClient, db_session):
    category = make_category(db_session)
    make_equipment(db_session, category, name="Şort L6 Rol")

    assert names(role_client, q="ŞORT L6") == ["Şort L6 Rol"]


def test_the_assignment_screen_request_still_works(depo_client: ApiClient, db_session):
    # Hussam's Zimmet Ver screen asks for active products, 100 per page.
    category = make_category(db_session)
    make_equipment(db_session, category, name="Aktif L6")
    make_equipment(db_session, category, name="Pasif L6", status=EquipmentStatus.PASIF)

    response = depo_client.get(URL, params={"status": "AKTIF", "page": 1, "page_size": 100})

    assert response.status_code == 200
    listed = [item["name"] for item in response.json()["items"]]
    assert "Aktif L6" in listed
    assert "Pasif L6" not in listed
