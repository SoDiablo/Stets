"""Assignments (persons, assignments, returns, exceptions) — request/response schemas.

Owner: Hussam (HUSSAM-ALSHARIF). Filled by: M2-HUS-01 (persons), M2-HUS-02 (assignment),
M2-HUS-03 (returns), M2-HUS-04 (overdue), M2-HUS-05 (exceptions), M2-HUS-06 (history).

Field names and shapes follow api-contracts §5; Turkish messages (NFR-09).
"""

from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.phone import Phone
from app.modules.assignments.models import PersonType, ReturnCondition


class AssignmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    person_id: int = Field(gt=0)
    equipment_id: int = Field(gt=0)
    quantity: int = Field(gt=0)
    issue_date: date | None = None
    due_date: date | None = None


class AssignmentExceptionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=5, max_length=500)

    @field_validator("reason")
    @classmethod
    def reason_must_contain_text(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 5:
            raise ValueError("Gerekçe en az 5 karakter olmalıdır.")
        return value


class AssignmentOut(BaseModel):
    assignment_id: int
    person: dict
    equipment: dict
    issued_by: dict
    quantity: int
    returned_qty: int
    open_qty: int
    issue_date: date
    due_date: date
    return_date: date | None = None
    return_condition: ReturnCondition | None = None
    status: str
    is_overdue: bool


class AssignmentReturnCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quantity: int = Field(gt=0)
    return_condition: ReturnCondition
    return_date: date | None = None
    note: str | None = Field(default=None, max_length=500)
    fault_description: str | None = Field(default=None, max_length=500)
    severity: str = Field(default="ORTA", max_length=30)


class AssignmentReturnOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    return_id: int
    assignment_id: int
    quantity: int
    return_condition: ReturnCondition
    return_date: date
    received_by: int
    fault_id: int | None
    note: str | None


class AssignmentReturnResponse(BaseModel):
    assignment: AssignmentOut
    return_: AssignmentReturnOut = Field(alias="return")
    fault_id: int | None = None

    model_config = ConfigDict(populate_by_name=True)


class AssignmentDetailOut(AssignmentOut):
    returns: list[AssignmentReturnOut]


class PersonOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    person_id: int
    full_name: str
    person_type: PersonType
    team_unit: str | None
    phone: str | None
    is_active: bool
    has_open_assignment_exception: bool = False


class PersonAssignmentHistoryOut(BaseModel):
    person: PersonOut
    assignments: list[AssignmentDetailOut]


class PersonCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str = Field(min_length=1, max_length=120)
    person_type: PersonType
    team_unit: str | None = Field(default=None, max_length=120)
    phone: Phone

    @field_validator("full_name")
    @classmethod
    def full_name_must_contain_text(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Ad Soyad boş olamaz.")
        return value.strip()


class PersonUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    person_type: PersonType | None = None
    team_unit: str | None = Field(default=None, max_length=120)
    phone: Phone | None = None  # a record without one must get it with its next edit (P3-H2)


class PersonStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_active: bool
