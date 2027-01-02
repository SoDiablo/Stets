"""QR entry/exit — request and response schemas (P3-K4). Owner: Kusai."""

import enum
from datetime import UTC, datetime, timedelta
from typing import Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.core.time import UtcDateTime
from app.modules.access.models import AccessDirection, AccessMethod

PASS_MAX_WINDOW = timedelta(hours=24)
PASS_MAX_USES = 10


class PointOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    point_id: int
    created_at: UtcDateTime


class AreaOut(BaseModel):
    """A QR-enabled area with its valid gate codes (None = not created yet)."""

    facility_id: int
    name: str
    entry: PointOut | None
    exit: PointOut | None


class InsideOut(BaseModel):
    """A member who is inside now."""

    user_id: int
    full_name: str
    facility_name: str
    entered_at: UtcDateTime


class ExitMethod(enum.StrEnum):
    QR_OKUT = "QR_OKUT"
    QR_OLUSTUR = "QR_OLUSTUR"
    ERISIM_QR = "ERISIM_QR"
    PERSONEL = "PERSONEL"
    OTOMATIK = "OTOMATIK"


class VisitOut(BaseModel):
    """One entry of the member and the exit that belongs to it (None = still inside)."""

    visit_id: int
    facility_name: str
    entered_at: UtcDateTime
    entry_method: AccessMethod
    exited_at: UtcDateTime | None
    exit_method: ExitMethod | None


class PointCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    direction: AccessDirection


class MemberQrOut(BaseModel):
    svg: str
    expires_in: int


class ScanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=200)


class ReaderScanRequest(ScanRequest):
    facility_id: int = Field(gt=0)
    direction: AccessDirection


class ScanResult(BaseModel):
    accepted: bool
    reason: str | None
    direction: AccessDirection | None
    facility_name: str | None
    member_name: str | None
    # Only for the staff at the gate reader: photo and phone to compare with the person (#189).
    member_user_id: int | None = None
    member_phone: str | None = None  # masked


class ReservationOption(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    reservation_id: int
    facility_name: str
    starts_at: UtcDateTime
    ends_at: UtcDateTime


class PassCreate(BaseModel):
    """Bound to a reservation, or to a time range (the reservation sets its own range)."""

    model_config = ConfigDict(extra="forbid")

    member_user_id: int = Field(gt=0)
    reservation_id: int | None = Field(None, gt=0)
    valid_from: AwareDatetime | None = None
    valid_until: AwareDatetime | None = None
    max_uses: int = Field(1, ge=1, le=PASS_MAX_USES)

    @field_validator("valid_from", "valid_until")
    @classmethod
    def as_stored(cls, value: datetime | None) -> datetime | None:
        return value and value.astimezone(UTC).replace(tzinfo=None, microsecond=0)

    @model_validator(mode="after")
    def one_kind_of_range(self) -> Self:
        if self.reservation_id is not None:
            if self.valid_from or self.valid_until:
                raise ValueError("Randevu seçildiğinde zaman aralığı girilmez.")
            return self
        if self.valid_from is None or self.valid_until is None:
            raise ValueError("Randevu veya başlangıç ve bitiş zamanı seçin.")
        if self.valid_until <= self.valid_from:
            raise ValueError("Bitiş, başlangıçtan sonra olmalıdır.")
        if self.valid_until - self.valid_from > PASS_MAX_WINDOW:
            raise ValueError("Erişim QR'ı en fazla 24 saat geçerli olabilir.")
        return self


class PassOut(BaseModel):
    pass_id: int
    member_name: str
    valid_from: UtcDateTime
    valid_until: UtcDateTime
    max_uses: int
    svg: str
