"""Uniform API errors.

Every error response has the same envelope:

    {"error": {"code": "BUSINESS_RULE", "rule": "BR-04", "message": "...", "details": {...}}}

`rule` and `details` appear only when they carry information. Messages are Turkish (NFR-09).
Services raise the exception classes below; routers never build error responses themselves.
"""

import logging
import re
import secrets
from typing import Any

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError
from starlette.exceptions import HTTPException as StarletteHTTPException

logger = logging.getLogger(__name__)

MYSQL_DUPLICATE_KEY = 1062
MYSQL_ROW_REFERENCED = 1451
MYSQL_REFERENCE_MISSING = 1452
_RULE_ID = re.compile(r"(BR|FR)-\d{2}")


class AppError(Exception):
    """Base class: an error with an HTTP status, a contract `code` and a Turkish message."""

    status_code = 500
    code = "INTERNAL_ERROR"

    def __init__(
        self,
        message: str,
        *,
        details: dict[str, Any] | None = None,
        rule: str | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.details = details
        self.rule = rule


class BusinessRuleError(AppError):
    """A business rule blocks the action → 409 with the rule id, e.g. BR-04."""

    status_code = 409
    code = "BUSINESS_RULE"

    def __init__(self, rule: str, message: str, details: dict[str, Any] | None = None) -> None:
        if not _RULE_ID.fullmatch(rule):
            raise ValueError(f"rule must look like 'BR-04' or 'FR-10', got {rule!r}")
        super().__init__(message, details=details, rule=rule)


class ValidationFailedError(AppError):
    """Input rejected by a check in the service layer (field-level, like schema validation)."""

    status_code = 400
    code = "VALIDATION_ERROR"

    def __init__(self, fields: dict[str, str], message: str = "Girilen bilgiler geçersiz.") -> None:
        super().__init__(message, details={"fields": fields})


class UnauthenticatedError(AppError):
    status_code = 401
    code = "UNAUTHENTICATED"

    def __init__(self, message: str = "Oturumunuz sona erdi. Lütfen tekrar giriş yapın.") -> None:
        super().__init__(message)


class InvalidCredentialsError(AppError):
    status_code = 401
    code = "INVALID_CREDENTIALS"

    def __init__(self, message: str = "E-posta adresi veya parola hatalı.") -> None:
        super().__init__(message)


class ForbiddenError(AppError):
    status_code = 403
    code = "FORBIDDEN"

    def __init__(self, message: str = "Bu işlem için yetkiniz yok.") -> None:
        super().__init__(message)


class AccountInactiveError(AppError):
    status_code = 403
    code = "ACCOUNT_INACTIVE"

    def __init__(self, message: str = "Hesabınız pasif durumdadır.") -> None:
        super().__init__(message)


class NotFoundError(AppError):
    status_code = 404
    code = "NOT_FOUND"

    def __init__(self, message: str = "Kayıt bulunamadı.") -> None:
        super().__init__(message)


class ConflictError(AppError):
    """Unique value already used (e-mail, serial number, category name, facility name)."""

    status_code = 409
    code = "CONFLICT"

    def __init__(
        self, message: str = "Bu kayıt zaten mevcut.", details: dict[str, Any] | None = None
    ) -> None:
        super().__init__(message, details=details)


class AccountLockedError(AppError):
    status_code = 423
    code = "ACCOUNT_LOCKED"

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, details=details)


class TooManyRequestsError(AppError):
    status_code = 429
    code = "TOO_MANY_REQUESTS"

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message, details=details)


def error_body(
    code: str, message: str, *, rule: str | None = None, details: dict[str, Any] | None = None
) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code}
    if rule is not None:
        error["rule"] = rule
    error["message"] = message
    if details is not None:
        error["details"] = details
    return {"error": error}


def _response(status_code: int, body: dict[str, Any]) -> JSONResponse:
    return JSONResponse(status_code=status_code, content=jsonable_encoder(body))


# --- Turkish messages for request validation (Pydantic error types) -------------------------

_VALIDATION_MESSAGES: dict[str, str] = {
    "missing": "Bu alan zorunludur.",
    "string_type": "Metin olmalıdır.",
    "string_too_short": "En az {min_length} karakter olmalıdır.",
    "string_too_long": "En fazla {max_length} karakter olabilir.",
    "string_pattern_mismatch": "Biçimi geçersiz.",
    "int_type": "Tam sayı olmalıdır.",
    "int_parsing": "Tam sayı olmalıdır.",
    "int_from_float": "Tam sayı olmalıdır.",
    "float_parsing": "Sayı olmalıdır.",
    "bool_parsing": "Evet/hayır değeri olmalıdır.",
    "greater_than": "{gt} değerinden büyük olmalıdır.",
    "greater_than_equal": "{ge} veya daha büyük olmalıdır.",
    "less_than": "{lt} değerinden küçük olmalıdır.",
    "less_than_equal": "{le} veya daha küçük olmalıdır.",
    "enum": "Geçersiz seçim.",
    "literal_error": "Geçersiz seçim.",
    "date_parsing": "Geçerli bir tarih olmalıdır (YYYY-AA-GG).",
    "date_from_datetime_parsing": "Geçerli bir tarih olmalıdır (YYYY-AA-GG).",
    "datetime_parsing": "Geçerli bir tarih ve saat olmalıdır.",
    "datetime_from_date_parsing": "Geçerli bir tarih ve saat olmalıdır.",
    "value_error": "{error}",
    "json_invalid": "İstek gövdesi geçerli JSON değil.",
    "model_attributes_type": "İstek gövdesi geçersiz.",
    "dict_type": "İstek gövdesi geçersiz.",
    "extra_forbidden": "Bu alana izin verilmez.",
}
_DEFAULT_VALIDATION_MESSAGE = "Geçersiz değer."
_REQUEST_PARTS = {"body", "query", "path", "header", "cookie"}


def _field_name(loc: tuple[Any, ...]) -> str:
    parts = [str(part) for part in loc if part not in _REQUEST_PARTS]
    return ".".join(parts) if parts else "body"


def _validation_message(error: dict[str, Any]) -> str:
    template = _VALIDATION_MESSAGES.get(error.get("type", ""), _DEFAULT_VALIDATION_MESSAGE)
    context = dict(error.get("ctx") or {})
    if "error" in context:
        # Custom validators raise ValueError with a Turkish message.
        context["error"] = str(context["error"])
    try:
        return template.format(**context)
    except (KeyError, IndexError):
        return _DEFAULT_VALIDATION_MESSAGE


def validation_fields(errors: list[dict[str, Any]]) -> dict[str, str]:
    """Map Pydantic errors to `{field: Turkish message}` (first message per field)."""
    fields: dict[str, str] = {}
    for error in errors:
        fields.setdefault(_field_name(tuple(error.get("loc", ()))), _validation_message(error))
    return fields


# --- Exception handlers ------------------------------------------------------------------------


async def _app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    return _response(
        exc.status_code, error_body(exc.code, exc.message, rule=exc.rule, details=exc.details)
    )


async def _request_validation_handler(
    _request: Request, exc: RequestValidationError
) -> JSONResponse:
    fields = validation_fields(list(exc.errors()))
    return _response(
        400,
        error_body("VALIDATION_ERROR", "Girilen bilgiler geçersiz.", details={"fields": fields}),
    )


_HTTP_ERRORS: dict[int, tuple[str, str]] = {
    401: ("UNAUTHENTICATED", "Oturumunuz sona erdi. Lütfen tekrar giriş yapın."),
    403: ("FORBIDDEN", "Bu işlem için yetkiniz yok."),
    404: ("NOT_FOUND", "İstenen kaynak bulunamadı."),
    # BR-15/BR-16: only never-used records can be deleted (core/deletion.py, #178); DELETE on any
    # other path gets 405 (team policy P-09).
    405: ("METHOD_NOT_ALLOWED", "Bu işlem desteklenmiyor."),
}


async def _http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    code, message = _HTTP_ERRORS.get(exc.status_code, ("HTTP_ERROR", "İstek işlenemedi."))
    response = _response(exc.status_code, error_body(code, message))
    if exc.headers:
        response.headers.update(exc.headers)
    return response


_INTEGRITY_MESSAGES = {
    MYSQL_DUPLICATE_KEY: "Bu kayıt zaten mevcut.",
    MYSQL_ROW_REFERENCED: "Bu kayıt kullanıldığı için silinemez. Pasif yapabilirsiniz.",
    MYSQL_REFERENCE_MISSING: "İlgili kayıt artık yok. Sayfayı yenileyip tekrar deneyin.",
}


async def _integrity_error_handler(_request: Request, exc: IntegrityError) -> JSONResponse:
    """Safety net for races: what slipped past the service check → 409."""
    code = exc.orig.args[0] if exc.orig is not None and exc.orig.args else None
    if code in _INTEGRITY_MESSAGES:
        return _response(409, error_body("CONFLICT", _INTEGRITY_MESSAGES[code]))
    return _unexpected(exc)


def _unexpected(exc: Exception) -> JSONResponse:
    """500 with a number that is also in the log, so a user can report it (#178)."""
    request_id = secrets.token_hex(4)
    logger.error("Unhandled error, request_id=%s", request_id, exc_info=exc)
    return _response(
        500,
        error_body(
            "INTERNAL_ERROR",
            f"Beklenmeyen bir hata oluştu. Hata numarası: {request_id}",
            details={"request_id": request_id},
        ),
    )


async def _unhandled_error_handler(_request: Request, exc: Exception) -> JSONResponse:
    return _unexpected(exc)


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error_handler)
    app.add_exception_handler(RequestValidationError, _request_validation_handler)
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    app.add_exception_handler(IntegrityError, _integrity_error_handler)
    app.add_exception_handler(Exception, _unhandled_error_handler)
