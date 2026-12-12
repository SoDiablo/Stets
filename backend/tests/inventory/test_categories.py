"""[L2] #10 - category management: list, create, edit (M2-LIN-02, FR-07).

Unique names ignore case with Turkish rules (team policy P-07, D-27). Categories are never
deleted (team policy P-04). Reading follows api-contracts §4 (Yönetici, Depo Sorumlusu, Teknik
Personel); only the Depo Sorumlusu creates and edits.
"""

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.models import RoleName
from app.modules.inventory.models import Category
from tests.clients import ApiClient
from tests.factories import make_category

URL = "/api/v1/categories"


def category_count(session: Session) -> int:
    return session.scalar(select(func.count()).select_from(Category)) or 0


# --- FR-07: list --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "role_client",
    [RoleName.YONETICI, RoleName.DEPO_SORUMLUSU, RoleName.TEKNIK_PERSONEL],
    indirect=True,
)
def test_at_fr_07_every_role_lists_categories_by_name(role_client: ApiClient, db_session):
    make_category(db_session, category_name="Top")
    make_category(db_session, category_name="Forma")
    make_category(db_session, category_name="Krampon", description="Futbol ayakkabısı")

    response = role_client.get(URL)

    assert response.status_code == 200
    rows = response.json()
    names = [row["category_name"] for row in rows]
    assert [n for n in names if n in {"Top", "Forma", "Krampon"}] == ["Forma", "Krampon", "Top"]
    krampon = next(row for row in rows if row["category_name"] == "Krampon")
    assert krampon["description"] == "Futbol ayakkabısı"
    assert set(krampon) == {"category_id", "category_name", "description"}


def test_list_needs_a_session(client: ApiClient):
    assert client.get(URL).status_code == 401


# --- FR-07: create ------------------------------------------------------------------------------


def test_at_fr_07_depo_creates_a_category(depo_client: ApiClient, db_session):
    response = depo_client.post(
        URL, json={"category_name": "  Antrenman   Malzemesi ", "description": "Koni, yelek"}
    )

    assert response.status_code == 201
    body = response.json()
    assert body["category_name"] == "Antrenman Malzemesi"
    assert body["description"] == "Koni, yelek"
    stored = db_session.get(Category, body["category_id"])
    assert stored is not None
    assert stored.category_name == "Antrenman Malzemesi"


def test_description_is_optional(depo_client: ApiClient):
    response = depo_client.post(URL, json={"category_name": "Aksesuar"})

    assert response.status_code == 201
    assert response.json()["description"] is None


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({}, "category_name"),
        ({"category_name": ""}, "category_name"),
        ({"category_name": "   "}, "category_name"),
        ({"category_name": "x" * 81}, "category_name"),
        ({"category_name": "Top", "description": "x" * 256}, "description"),
        ({"category_name": "Top", "is_active": False}, "is_active"),
    ],
)
def test_invalid_create_body_is_400_with_a_turkish_field_message(
    depo_client: ApiClient, db_session, body, field
):
    before = category_count(db_session)

    response = depo_client.post(URL, json=body)

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert field in error["details"]["fields"]
    assert category_count(db_session) == before


@pytest.mark.parametrize(
    ("existing", "new"),
    [
        ("Top", "Top"),
        ("Top", "TOP"),
        ("Forma", "forma"),
        # Turkish collation (D-27): dotted İ matches i, dotless ı matches I.
        ("İp", "ip"),
        ("ısınma", "ISINMA"),
    ],
)
def test_at_fr_07_duplicate_name_with_turkish_case_rules_is_409(
    depo_client: ApiClient, db_session, existing, new
):
    make_category(db_session, category_name=existing)
    before = category_count(db_session)

    response = depo_client.post(URL, json={"category_name": new})

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "CONFLICT"
    assert error["message"] == "Bu adla kayıtlı bir kategori zaten var."
    assert "category_name" in error["details"]["fields"]
    assert category_count(db_session) == before


def test_turkish_dotless_and_dotted_i_are_different_letters(depo_client: ApiClient, db_session):
    # utf8mb4_turkish_ci keeps ı/I and i/İ apart, so "Kılıf" and "Kilif" are two names.
    make_category(db_session, category_name="Kılıf")

    assert depo_client.post(URL, json={"category_name": "Kilif"}).status_code == 201


# --- FR-07: edit --------------------------------------------------------------------------------


def test_at_fr_07_depo_renames_a_category(depo_client: ApiClient, db_session):
    category = make_category(db_session, category_name="Toplar", description="Eski")

    response = depo_client.patch(
        f"{URL}/{category.category_id}", json={"category_name": "Top", "description": None}
    )

    assert response.status_code == 200
    assert response.json() == {
        "category_id": category.category_id,
        "category_name": "Top",
        "description": None,
    }
    db_session.refresh(category)
    assert (category.category_name, category.description) == ("Top", None)


def test_edit_changes_only_the_fields_that_are_sent(depo_client: ApiClient, db_session):
    category = make_category(db_session, category_name="Forma", description="Maç forması")

    response = depo_client.patch(f"{URL}/{category.category_id}", json={"description": "Yeni"})

    assert response.status_code == 200
    assert response.json()["category_name"] == "Forma"
    assert response.json()["description"] == "Yeni"


def test_changing_only_the_case_of_the_own_name_is_allowed(depo_client: ApiClient, db_session):
    category = make_category(db_session, category_name="top")

    response = depo_client.patch(f"{URL}/{category.category_id}", json={"category_name": "Top"})

    assert response.status_code == 200
    assert response.json()["category_name"] == "Top"


def test_renaming_to_another_categorys_name_is_409(depo_client: ApiClient, db_session):
    make_category(db_session, category_name="İp")
    category = make_category(db_session, category_name="Halat")

    response = depo_client.patch(f"{URL}/{category.category_id}", json={"category_name": "ip"})

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "CONFLICT"
    db_session.refresh(category)
    assert category.category_name == "Halat"


def test_the_name_cannot_be_cleared(depo_client: ApiClient, db_session):
    category = make_category(db_session, category_name="Forma")

    response = depo_client.patch(f"{URL}/{category.category_id}", json={"category_name": None})

    assert response.status_code == 400
    assert "category_name" in response.json()["error"]["details"]["fields"]


def test_editing_an_unknown_category_is_404(depo_client: ApiClient):
    response = depo_client.patch(f"{URL}/999999", json={"category_name": "Yok"})

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Kategori bulunamadı."


# --- Roles (FR-03): only the Depo Sorumlusu writes ----------------------------------------------


@pytest.mark.parametrize(
    "role_client", [RoleName.YONETICI, RoleName.TEKNIK_PERSONEL], indirect=True
)
def test_other_roles_cannot_create_or_edit(role_client: ApiClient, db_session):
    category = make_category(db_session, category_name="Forma")

    created = role_client.post(URL, json={"category_name": "Yeni"})
    edited = role_client.patch(f"{URL}/{category.category_id}", json={"category_name": "Değişti"})

    assert created.status_code == 403
    assert edited.status_code == 403
    db_session.refresh(category)
    assert category.category_name == "Forma"


# --- P-04: no delete ----------------------------------------------------------------------------


def test_categories_cannot_be_deleted(depo_client: ApiClient, db_session):
    category = make_category(db_session, category_name="Forma")

    response = depo_client.delete(f"{URL}/{category.category_id}")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "METHOD_NOT_ALLOWED"
    assert db_session.get(Category, category.category_id) is not None
