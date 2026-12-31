"""Turkish phone numbers: one format check and one stored form for every module (P3-K1, P3-H2)."""

import re
from typing import Annotated

from pydantic import AfterValidator, Field

PHONE_MESSAGE = "Geçerli bir telefon numarası girin (ör. 0532 000 00 00)."
_SEPARATORS = re.compile(r"[\s().-]")
_NUMBER = re.compile(r"(?:\+90|0090|90|0)?([2-5][0-9]{9})")


def normalize_phone(value: str) -> str:
    """`+90 (532) 000-00-00`, `5320000000`, … → `0532 000 00 00`; ValueError otherwise."""
    match = _NUMBER.fullmatch(_SEPARATORS.sub("", value))
    if match is None:
        raise ValueError(PHONE_MESSAGE)
    digits = match.group(1)
    return f"0{digits[:3]} {digits[3:6]} {digits[6:8]} {digits[8:]}"


Phone = Annotated[str, Field(min_length=1, max_length=30), AfterValidator(normalize_phone)]
