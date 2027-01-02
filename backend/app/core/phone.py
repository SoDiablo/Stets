"""Phone numbers: one format check and one stored form for every module (P3-K1, P3-H2)."""

import re
from typing import Annotated, Any

from pydantic import AfterValidator, Field
from sqlalchemy import ColumnElement, func

PHONE_MESSAGE = "Geçerli bir telefon numarası girin (ör. 0532 000 00 00 veya +49 151 23456789)."
_SEPARATORS = re.compile(r"[\s().-]")
_TURKISH = re.compile(r"(?:\+90|0090|90|0)?([2-5][0-9]{9})")
# E.164: + and at most 15 digits. +90 is excluded, so a wrong Turkish number is not let through.
_INTERNATIONAL = re.compile(r"\+(?!90)[1-9][0-9]{6,14}")


def normalize_phone(value: str) -> str:
    """Turkish: `+90 (532) 000-00-00`, `5320000000`, … → `0532 000 00 00`.
    Other countries: `+49 (151) 234-56789` → `+4915123456789`. ValueError otherwise.
    """
    compact = _SEPARATORS.sub("", value)
    if _INTERNATIONAL.fullmatch(compact):
        return compact
    match = _TURKISH.fullmatch(compact)
    if match is None:
        raise ValueError(PHONE_MESSAGE)
    digits = match.group(1)
    return f"0{digits[:3]} {digits[3:6]} {digits[6:8]} {digits[8:]}"


def mask_phone(phone: str | None) -> str | None:
    """`0532 000 00 12` → `0532 *** ** 12`; enough to recognise a number, not to call it (#178)."""
    return phone and f"{phone[:4]} *** ** {phone[-2:]}"


def phone_contains(column: Any, text: str) -> ColumnElement[bool] | None:
    """Search condition for a stored phone; None when `text` is not part of a number.

    Spaces and the way the country code is written do not matter: `532000`, `0532 000`, `+90 532`.
    """
    compact = re.sub(r"^(?:\+90|0090|90(?=[2-5][0-9]{9}$))", "0", _SEPARATORS.sub("", text))
    if re.fullmatch(r"\+?[0-9]{3,}", compact) is None:
        return None
    return func.replace(column, " ", "").contains(compact, autoescape=True)


Phone = Annotated[str, Field(min_length=1, max_length=30), AfterValidator(normalize_phone)]
