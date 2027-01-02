"""Uniform error envelope and status codes (contract: API errors table; M1-KUS-03)."""

import enum
from datetime import date

import pymysql
import pytest
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.exc import IntegrityError

from app.core.errors import (
    AccountInactiveError,
    AccountLockedError,
    AppError,
    BusinessRuleError,
    ConflictError,
    ForbiddenError,
    InvalidCredentialsError,
    NotFoundError,
    UnauthenticatedError,
    ValidationFailedError,
    register_exception_handlers,
)
from app.core.pagination import PageParams, page_params
from app.main import app as stets_app


class Size(enum.StrEnum):
    KUCUK = "KUCUK"
    BUYUK = "BUYUK"


class Payload(BaseModel):
    name: str = Field(min_length=2, max_length=5)
    quantity: int = Field(gt=0)
    size: Size
    due: date | None = None

    @field_validator("name")
    @classmethod
    def no_digits(cls, value: str) -> str:
        if any(character.isdigit() for character in value):
            raise ValueError("Ad rakam içeremez.")
        return value


RAISED: dict[str, AppError] = {
    "unauthenticated": UnauthenticatedError(),
    "credentials": InvalidCredentialsError(),
    "forbidden": ForbiddenError(),
    "inactive": AccountInactiveError(),
    "not-found": NotFoundError(),
    "conflict": ConflictError(),
    "locked": AccountLockedError(
        "Hesabınız kilitlendi.", details={"locked_until": "2026-11-03T09:30:00Z"}
    ),
    "service-validation": ValidationFailedError({"note": "Düzeltme için açıklama zorunludur."}),
}


def build_app() -> FastAPI:
    app = FastAPI()
    register_exception_handlers(app)

    @app.post("/items")
    def create_item(payload: Payload) -> dict[str, str]:
        return {"name": payload.name}

    @app.get("/rule")
    def rule() -> None:
        raise BusinessRuleError(
            "BR-04",
            "Zimmet miktarı kullanılabilir stoktan fazla olamaz.",
            {"available": 3, "requested": 5},
        )

    @app.get("/raise/{name}")
    def raise_named(name: str) -> None:
        raise RAISED[name]

    @app.get("/duplicate")
    def duplicate() -> None:
        raise IntegrityError("INSERT", {}, pymysql.err.IntegrityError(1062, "Duplicate entry"))

    @app.get("/missing-parent")
    def missing_parent() -> None:
        raise IntegrityError("INSERT", {}, pymysql.err.IntegrityError(1452, "FK fails"))

    @app.get("/null-column")
    def null_column() -> None:
        raise IntegrityError("INSERT", {}, pymysql.err.IntegrityError(1048, "cannot be null"))

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("secret internal detail")

    @app.get("/page")
    def page(params: PageParams = Depends(page_params)) -> dict[str, int]:
        return {"page": params.page, "page_size": params.page_size}

    return app


client = TestClient(build_app(), raise_server_exceptions=False)
stets_client = TestClient(stets_app)


def test_business_rule_error_matches_the_contract_example():
    response = client.get("/rule")

    assert response.status_code == 409
    assert response.json() == {
        "error": {
            "code": "BUSINESS_RULE",
            "rule": "BR-04",
            "message": "Zimmet miktarı kullanılabilir stoktan fazla olamaz.",
            "details": {"available": 3, "requested": 5},
        }
    }


def test_business_rule_requires_a_rule_id():
    with pytest.raises(ValueError):
        BusinessRuleError("stok yetersiz", "x")


@pytest.mark.parametrize(
    ("name", "status", "code", "message"),
    [
        (
            "unauthenticated",
            401,
            "UNAUTHENTICATED",
            "Oturumunuz sona erdi. Lütfen tekrar giriş yapın.",
        ),
        ("credentials", 401, "INVALID_CREDENTIALS", "E-posta adresi veya parola hatalı."),
        ("forbidden", 403, "FORBIDDEN", "Bu işlem için yetkiniz yok."),
        ("inactive", 403, "ACCOUNT_INACTIVE", "Hesabınız pasif durumdadır."),
        ("not-found", 404, "NOT_FOUND", "Kayıt bulunamadı."),
        ("conflict", 409, "CONFLICT", "Bu kayıt zaten mevcut."),
        ("locked", 423, "ACCOUNT_LOCKED", "Hesabınız kilitlendi."),
        ("service-validation", 400, "VALIDATION_ERROR", "Girilen bilgiler geçersiz."),
    ],
)
def test_error_classes_map_to_contract_codes(name: str, status: int, code: str, message: str):
    response = client.get(f"/raise/{name}")

    assert response.status_code == status
    error = response.json()["error"]
    assert (error["code"], error["message"]) == (code, message)
    assert "rule" not in error


def test_locked_and_service_validation_carry_details():
    locked = client.get("/raise/locked").json()["error"]
    invalid = client.get("/raise/service-validation").json()["error"]

    assert locked["details"] == {"locked_until": "2026-11-03T09:30:00Z"}
    assert invalid["details"] == {"fields": {"note": "Düzeltme için açıklama zorunludur."}}


def test_missing_fields_give_turkish_messages_per_field():
    response = client.post("/items", json={})

    assert response.status_code == 400
    assert response.json() == {
        "error": {
            "code": "VALIDATION_ERROR",
            "message": "Girilen bilgiler geçersiz.",
            "details": {
                "fields": {
                    "name": "Bu alan zorunludur.",
                    "quantity": "Bu alan zorunludur.",
                    "size": "Bu alan zorunludur.",
                }
            },
        }
    }


@pytest.mark.parametrize(
    ("payload", "field", "message"),
    [
        ({"name": "a"}, "name", "En az 2 karakter olmalıdır."),
        ({"name": "abcdef"}, "name", "En fazla 5 karakter olabilir."),
        ({"name": "ab1"}, "name", "Ad rakam içeremez."),
        ({"quantity": 0}, "quantity", "0 değerinden büyük olmalıdır."),
        ({"quantity": "beş"}, "quantity", "Tam sayı olmalıdır."),
        ({"size": "ORTA"}, "size", "Geçersiz seçim."),
        ({"due": "2026-13-01"}, "due", "Geçerli bir tarih olmalıdır (YYYY-AA-GG)."),
    ],
)
def test_invalid_values_give_turkish_messages(payload: dict, field: str, message: str):
    body = {"name": "Top", "quantity": 1, "size": "KUCUK"} | payload

    response = client.post("/items", json=body)

    assert response.status_code == 400
    assert response.json()["error"]["details"]["fields"][field] == message


def test_malformed_json_is_a_validation_error():
    response = client.post(
        "/items", content=b"{not json", headers={"Content-Type": "application/json"}
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert (
        "İstek gövdesi geçerli JSON değil."
        in response.json()["error"]["details"]["fields"].values()
    )


def test_duplicate_key_from_database_becomes_conflict():
    response = client.get("/duplicate")

    assert response.status_code == 409
    assert response.json()["error"] == {"code": "CONFLICT", "message": "Bu kayıt zaten mevcut."}


def test_a_parent_deleted_in_the_meantime_becomes_conflict():
    """#178: a record can be deleted while another request starts to use it."""
    response = client.get("/missing-parent")

    assert response.status_code == 409
    assert response.json()["error"]["message"].startswith("İlgili kayıt artık yok.")


def test_other_integrity_errors_are_internal_errors():
    response = client.get("/null-column")

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL_ERROR"


def test_unexpected_error_hides_internal_details(caplog):
    response = client.get("/boom")

    assert response.status_code == 500
    error = response.json()["error"]
    request_id = error["details"]["request_id"]
    assert error["code"] == "INTERNAL_ERROR"
    assert error["message"] == f"Beklenmeyen bir hata oluştu. Hata numarası: {request_id}"
    assert "secret" not in response.text
    assert request_id in caplog.text  # the same number is in the log (#178)


def test_unknown_route_uses_the_envelope():
    response = stets_client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_delete_is_rejected_with_405_envelope():
    response = stets_client.delete("/api/v1/health")

    assert response.status_code == 405
    assert response.json() == {
        "error": {"code": "METHOD_NOT_ALLOWED", "message": "Bu işlem desteklenmiyor."}
    }
    assert response.headers["allow"] == "GET"


def test_page_parameters_default_to_page_1_size_20():
    assert client.get("/page").json() == {"page": 1, "page_size": 20}


@pytest.mark.parametrize(
    ("query", "field", "message"),
    [
        ("page=0", "page", "1 veya daha büyük olmalıdır."),
        ("page_size=101", "page_size", "100 veya daha küçük olmalıdır."),
        ("page_size=0", "page_size", "1 veya daha büyük olmalıdır."),
    ],
)
def test_page_parameters_are_validated(query: str, field: str, message: str):
    response = client.get(f"/page?{query}")

    assert response.status_code == 400
    assert response.json()["error"]["details"]["fields"] == {field: message}
