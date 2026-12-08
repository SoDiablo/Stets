"""Pagination and sorting helpers against the real database (M1-KUS-03)."""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import ValidationFailedError
from app.core.pagination import PageParams, apply_sort, paginate
from app.modules.inventory.models import Category

SORTABLE = {"category_name": Category.category_name, "category_id": Category.category_id}


@pytest.fixture
def categories(db_session: Session) -> None:
    db_session.add_all(Category(category_name=f"Sayfa {number:02d}") for number in range(1, 26))
    db_session.flush()


def page_of(session: Session, page: int, size: int, sort: str | None = None) -> list[str]:
    statement = select(Category).where(Category.category_name.like("Sayfa %"))
    statement = apply_sort(statement, sort, SORTABLE, default="category_name").order_by(
        Category.category_id
    )
    result = paginate(session, statement, PageParams(page=page, page_size=size))
    assert result.total == 25
    assert (result.page, result.page_size) == (page, size)
    return [category.category_name for category in result.items]


@pytest.mark.usefixtures("categories")
def test_middle_last_and_empty_pages(db_session: Session):
    assert page_of(db_session, 2, 10) == [f"Sayfa {n:02d}" for n in range(11, 21)]
    assert page_of(db_session, 3, 10) == [f"Sayfa {n:02d}" for n in range(21, 26)]
    assert page_of(db_session, 4, 10) == []


@pytest.mark.usefixtures("categories")
def test_descending_sort(db_session: Session):
    assert page_of(db_session, 1, 3, sort="-category_name") == ["Sayfa 25", "Sayfa 24", "Sayfa 23"]


def test_unknown_sort_field_is_a_validation_error():
    with pytest.raises(ValidationFailedError) as raised:
        apply_sort(select(Category), "password_hash", SORTABLE, default="category_name")

    assert raised.value.details == {
        "fields": {"sort": "Geçersiz sıralama alanı. Seçenekler: category_id, category_name."}
    }


def test_sorting_follows_turkish_alphabet(db_session: Session):
    names = ["Şapka", "Saat", "İp", "Ilık Su", "Çanta", "Cep"]
    db_session.add_all(Category(category_name=name) for name in names)
    db_session.flush()

    statement = apply_sort(
        select(Category.category_name).where(Category.category_name.in_(names)),
        None,
        SORTABLE,
        default="category_name",
    )
    result = paginate(db_session, statement, PageParams())

    # C < Ç, I (ı) < İ, S < Ş
    assert result.items == ["Cep", "Çanta", "Ilık Su", "İp", "Saat", "Şapka"]


def test_multi_column_select_returns_rows(db_session: Session):
    db_session.add(Category(category_name="Satır Testi"))
    db_session.flush()

    statement = select(Category.category_id, Category.category_name).where(
        Category.category_name == "Satır Testi"
    )
    result = paginate(db_session, statement, PageParams())

    assert result.total == 1
    assert result.items[0].category_name == "Satır Testi"
