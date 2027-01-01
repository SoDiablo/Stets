"""Closures of an area - request/response schemas (P3-Hi3, #132). Owner: Hilana.

`POST /reservations/closures` and `GET /reservations/closures` (contract approved by Kusai).
Times arrive with a time zone (ISO 8601) and are stored as naive UTC by the facilities service.
"""

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from app.core.time import UtcDateTime

REASON_MAX = 500


class ClosureCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    facility_id: int = Field(gt=0)
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    reason: str = Field(max_length=REASON_MAX)

    @field_validator("reason")
    @classmethod
    def reason_is_written(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Kapanış için gerekçe yazın.")
        return value

    @field_validator("ends_at")
    @classmethod
    def ends_after_start(cls, value: AwareDatetime, info: ValidationInfo) -> AwareDatetime:
        starts_at = info.data.get("starts_at")
        if starts_at is not None and value <= starts_at:
            raise ValueError("Kapanış bitişi başlangıcından sonra olmalıdır.")
        return value


class ClosureCreated(BaseModel):
    closure_id: int
    # Reservations set to ERTELENDI (not the number of members).
    postponed_count: int


class ClosureOut(BaseModel):
    closure_id: int
    starts_at: UtcDateTime
    ends_at: UtcDateTime
    reason: str
    created_by_name: str
