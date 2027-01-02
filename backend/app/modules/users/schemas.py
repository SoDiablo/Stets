"""Request/response schemas for /roles and /users (api-contracts §3). Owner: Kusai — M2-KUS-01."""

import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.core.phone import Phone
from app.core.security import BCRYPT_MAX_BYTES, check_new_password, normalize_email
from app.core.time import UtcDateTime

# Team policy P-01 (approved): passwords have at least 8 characters. bcrypt reads at most 72 bytes.
PASSWORD_MIN_LENGTH = 8

# Deliberately simple: the demo domain `stets.local` is a reserved name that strict e-mail
# validation (EmailStr) rejects.
_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")


def _email(value: str) -> str:
    value = normalize_email(value)
    if not _EMAIL.fullmatch(value):
        raise ValueError("Geçerli bir e-posta adresi girin.")
    return value


def _full_name(value: str) -> str:
    value = " ".join(value.split())
    if not value:
        raise ValueError("Ad soyad boş olamaz.")
    return value


def _password(value: str) -> str:
    if len(value.encode("utf-8")) > BCRYPT_MAX_BYTES:
        raise ValueError("Parola çok uzun (en fazla 72 bayt).")
    return value


Email = Annotated[str, Field(min_length=3, max_length=190), AfterValidator(_email)]
FullName = Annotated[str, Field(min_length=1, max_length=120), AfterValidator(_full_name)]
Password = Annotated[
    str,
    Field(min_length=PASSWORD_MIN_LENGTH, max_length=BCRYPT_MAX_BYTES),
    AfterValidator(_password),
]
MemberPassword = Annotated[
    str,
    Field(min_length=PASSWORD_MIN_LENGTH, max_length=BCRYPT_MAX_BYTES),
    AfterValidator(check_new_password),
]


class RoleOut(BaseModel):
    """`GET /roles` item."""

    model_config = ConfigDict(from_attributes=True)

    role_id: int
    role_name: str
    description: str | None


class UserRoleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    role_id: int
    role_name: str


class UserOut(BaseModel):
    """User object (api-contracts §3). Never contains `password_hash`."""

    model_config = ConfigDict(from_attributes=True)

    user_id: int
    full_name: str
    email: str
    phone: str | None
    role: UserRoleOut
    is_active: bool
    locked_until: UtcDateTime | None
    created_at: UtcDateTime
    anonymized_at: UtcDateTime | None


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: FullName
    email: Email
    phone: Phone  # P3-H2 (#122): shown on the zimmet details to the person who receives it
    role_id: int = Field(ge=1)
    password: Password


class UserUpdate(BaseModel):
    """Partial update; only the fields that are sent change. `null` is not a value here."""

    model_config = ConfigDict(extra="forbid")

    full_name: FullName | None = None
    email: Email | None = None
    phone: Phone | None = None
    role_id: int | None = Field(default=None, ge=1)


class UserStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool


# --- Members (P3-K1) ---------------------------------------------------------------------------


class MemberFields(BaseModel):
    """No role field: the account is always UYE (extra → 400)."""

    model_config = ConfigDict(extra="forbid")

    full_name: FullName
    email: Email
    phone: Phone
    password: MemberPassword


class MemberRegister(MemberFields):
    """`POST /members/register`. The member confirms having read the Aydınlatma Metni (#178)."""

    privacy_notice_version: str = Field(min_length=1, max_length=20)


class MemberCreate(MemberFields):
    """`POST /members` (staff). Without `person_id` a new person record is created."""

    person_id: int | None = Field(default=None, ge=1)


class MemberUpdate(BaseModel):
    """`PATCH /members/{user_id}` (staff). Nothing else can be sent: no role, e-mail or password."""

    model_config = ConfigDict(extra="forbid")

    full_name: FullName
    phone: Phone


class MemberOut(UserOut):
    person_id: int | None


class LinkablePersonOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    person_id: int
    full_name: str
    person_type: str
    team_unit: str | None
    phone: str | None
