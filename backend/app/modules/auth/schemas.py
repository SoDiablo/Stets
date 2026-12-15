"""Request/response schemas for /auth (api-contracts §3). Owner: Kusai."""

from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.core.security import BCRYPT_MAX_BYTES
from app.core.time import UtcDateTime

# Team policy P-01 (approved): at least 8 characters; bcrypt reads at most 72 bytes. A new password
# set by the user also needs a letter and a digit (UI-5, FR-05). Same limit as users.schemas.
PASSWORD_MIN_LENGTH = 8


def _new_password(value: str) -> str:
    if len(value.encode("utf-8")) > BCRYPT_MAX_BYTES:
        raise ValueError("Parola çok uzun (en fazla 72 bayt).")
    if not any(char.isalpha() for char in value) or not any(char.isdigit() for char in value):
        raise ValueError("Parola en az bir harf ve bir rakam içermelidir.")
    return value


NewPassword = Annotated[
    str,
    Field(min_length=PASSWORD_MIN_LENGTH, max_length=BCRYPT_MAX_BYTES),
    AfterValidator(_new_password),
]


class LoginRequest(BaseModel):
    # Plain string, not EmailStr: the demo domain `stets.local` is a reserved name that strict
    # e-mail validation rejects. Any unknown value simply fails with INVALID_CREDENTIALS.
    email: str = Field(min_length=1, max_length=190)
    password: str = Field(min_length=1, max_length=256)


class PasswordChangeRequest(BaseModel):
    """`POST /auth/password/change` (FR-05). The values are never logged or returned."""

    current_password: str = Field(min_length=1, max_length=256)
    new_password: NewPassword


class RoleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    role_id: int
    role_name: str


class UserOut(BaseModel):
    """User object (api-contracts §3). Never contains `password_hash`."""

    model_config = ConfigDict(from_attributes=True)

    user_id: int
    full_name: str
    email: str
    role: RoleOut
    is_active: bool
    locked_until: UtcDateTime | None
    created_at: UtcDateTime


class MeOut(BaseModel):
    """`GET /auth/me` — the logged-in user's identity and role (FR-03)."""

    model_config = ConfigDict(from_attributes=True)

    user_id: int
    full_name: str
    email: str
    role: RoleOut
