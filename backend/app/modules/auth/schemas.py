"""Request/response schemas for /auth (api-contracts §3). Owner: Kusai."""

from pydantic import BaseModel, ConfigDict, Field

from app.core.time import UtcDateTime


class LoginRequest(BaseModel):
    # Plain string, not EmailStr: the demo domain `stets.local` is a reserved name that strict
    # e-mail validation rejects. Any unknown value simply fails with INVALID_CREDENTIALS.
    email: str = Field(min_length=1, max_length=190)
    password: str = Field(min_length=1, max_length=256)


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
