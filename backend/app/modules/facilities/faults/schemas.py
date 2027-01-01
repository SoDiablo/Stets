"""Faults (reports, transitions, scrap, unusable equipment) — request/response schemas.

Owner: Hilana (hilananassar). Filled by: [F5] #21 (M2-HIL-05), [F6] #22 (repair, M2-HIL-06).

Field names and shapes follow api-contracts §6; Turkish messages (NFR-09).
"""

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from app.core.time import UtcDateTime
from app.modules.facilities.faults.models import FaultSeverity, FaultStatus, RoomFaultDegree


def _required_text(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("Arıza açıklaması boş olamaz.")
    return value


def _optional_text(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    return value or None


Description = Annotated[str, Field(min_length=1, max_length=1000), AfterValidator(_required_text)]
Note = Annotated[str | None, Field(max_length=1000), AfterValidator(_optional_text)]

FaultTarget = Literal["EKIPMAN", "SAHA"]
# Transitions a user makes (FR-34); HURDA comes only with the scrap approval (postponed in the MVP).
TransitionStatus = Literal["INCELEMEDE", "ONARIMDA", "COZULDU"]


class FaultCreate(BaseModel):
    """`POST /faults` (FR-33, FR-35, SRS §8.4): exactly one target; equipment needs a quantity."""

    model_config = ConfigDict(extra="forbid")

    equipment_id: int | None = Field(None, gt=0)
    facility_id: int | None = Field(None, gt=0)
    description: Description
    severity: FaultSeverity
    affected_qty: int | None = Field(None, gt=0)
    # P3-Hi4 (#133): required for a changing-room fault, not allowed for anything else.
    room_fault_degree: RoomFaultDegree | None = None


class FaultTransition(BaseModel):
    """`POST /faults/{id}/transitions` (FR-34): Açık → İncelemede → Onarımda → Çözüldü."""

    model_config = ConfigDict(extra="forbid")

    to_status: TransitionStatus
    note: Note = None


class ScrapRequestOut(BaseModel):
    request_id: int
    fault_id: int
    equipment_id: int
    quantity: int
    reason: str
    requested_by: int
    requested_at: UtcDateTime
    status: str
    decided_by: int | None
    decided_at: UtcDateTime | None
    decision_note: str | None
    # UI-6 / F2: the name of the requester and of the person who decided.
    requested_by_name: str | None = None
    decided_by_name: str | None = None


class FaultOut(BaseModel):
    fault_id: int
    target: FaultTarget
    equipment_id: int | None
    equipment_name: str | None
    serial_no: str | None
    facility_id: int | None
    facility_name: str | None
    description: str
    severity: FaultSeverity
    affected_qty: int | None
    room_fault_degree: RoomFaultDegree | None = None
    status: FaultStatus
    reported_by: int
    reported_by_name: str
    reported_at: UtcDateTime
    resolved_at: UtcDateTime | None
    resolution_note: str | None
    # D-08: a scrap request waits for the Depo Sorumlusu ("Hurda Onayı Bekliyor", P3-L4).
    scrap_requested_at: UtcDateTime | None
    # UI-6 / F2: the scrap requests of this fault (every role sees the history).
    scrap_requests: list["ScrapRequestOut"] = []
    # P3-Hi4 (#133): only in the answer to POST /faults for a major changing-room fault; the open
    # changing rooms of the same sport area. Empty everywhere else.
    alternative_rooms: list["AlternativeRoomOut"] = []
    # P3-Hi4 (#133): only in the answer to POST /faults when a major fault closed the last open
    # changing room and the sport area was closed until the end of today. None everywhere else.
    postponed_count: int | None = None


class AlternativeRoomOut(BaseModel):
    facility_id: int
    name: str


class ScrapRequestCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: int = Field(gt=0)
    reason: Description


class ScrapRequestDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: Note = None


class UnusableEquipmentOut(BaseModel):
    equipment_id: int
    name: str
    category: dict
    serial_no: str | None
    track_type: str
    status: str
    stock_qty: int
    faulty_qty: int
    open_fault_count: int
    reason: str
    fault_ids: list[int]
    reported_at: UtcDateTime | None
