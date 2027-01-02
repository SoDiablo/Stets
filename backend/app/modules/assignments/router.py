"""Assignments (persons, assignments, returns, exceptions) — API router.

Owner: Hussam (HUSSAM-ALSHARIF). Filled by: M2-HUS-01 (persons), M2-HUS-02 (assignment),
M2-HUS-03 (returns), M2-HUS-04 (overdue), M2-HUS-05 (exceptions), M2-HUS-06 (history).

Paths: /persons, /assignments (api-contracts §5). This module serves several
resources, so the router has no common prefix: write the full path on each endpoint.
Registered in app/main.py — do not edit main.py; add endpoints only in this file.
Every endpoint declares require_roles(...) or current_user (system-architecture §5).
"""

from datetime import date

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import RoleName, User
from app.core.pagination import Page, PageParams, page_params
from app.core.rbac import require_roles
from app.modules.assignments import service
from app.modules.assignments.models import AssignmentStatus, PersonType
from app.modules.assignments.schemas import (
    AssignmentCreate,
    AssignmentDetailOut,
    AssignmentExceptionCreate,
    AssignmentOut,
    AssignmentReturnCreate,
    AssignmentReturnResponse,
    PersonAssignmentHistoryOut,
    PersonCreate,
    PersonOut,
    PersonStatusUpdate,
    PersonUpdate,
)

router = APIRouter(tags=["Zimmet / İade"])

read_persons = require_roles(RoleName.YONETICI, RoleName.DEPO_SORUMLUSU)
write_persons = require_roles(RoleName.DEPO_SORUMLUSU)
edit_persons = require_roles(RoleName.YONETICI, RoleName.DEPO_SORUMLUSU)
read_assignments = require_roles(RoleName.YONETICI, RoleName.DEPO_SORUMLUSU)
manager_only = require_roles(RoleName.YONETICI)


@router.get(
    "/persons",
    response_model=Page[PersonOut],
    summary="Kişileri listele",
    description="Personel ve sporcu kayıtlarını arama ve filtrelerle listeler (FR-16).",
)
def list_persons(
    q: str | None = Query(None, max_length=120),
    person_type: PersonType | None = Query(None),
    team_unit: str | None = Query(None, max_length=120),
    is_active: bool | None = Query(None),
    page: PageParams = Depends(page_params),
    user: User = Depends(read_persons),
    session: Session = Depends(get_db),
):
    return service.list_persons(
        session,
        page,
        viewer=user,
        q=q,
        person_type=person_type,
        team_unit=team_unit,
        is_active=is_active,
    )


@router.post(
    "/persons",
    response_model=PersonOut,
    status_code=status.HTTP_201_CREATED,
    summary="Kişi oluştur",
    description="Yeni personel veya sporcu kaydı oluşturur (FR-16).",
)
def create_person(
    body: PersonCreate, user: User = Depends(write_persons), session: Session = Depends(get_db)
):
    return service.create_person(session, user, body)


@router.patch(
    "/persons/{person_id}",
    response_model=PersonOut,
    summary="Kişiyi düzenle",
    description=(
        "Kişinin bilgilerini günceller (FR-16). Kişi bir üye hesabına bağlıysa hesabın telefonu "
        "da aynı işlemde güncellenir."
    ),
)
def update_person(
    person_id: int,
    body: PersonUpdate,
    user: User = Depends(edit_persons),
    session: Session = Depends(get_db),
):
    return service.person_view(session, user, service.update_person(session, user, person_id, body))


@router.patch(
    "/persons/{person_id}/status",
    response_model=PersonOut,
    summary="Kişiyi aktifleştir veya pasife al",
    description="Kişiler silinmez; pasife alınır veya aktifleştirilir (FR-16).",
)
def set_person_status(
    person_id: int,
    body: PersonStatusUpdate,
    user: User = Depends(write_persons),
    session: Session = Depends(get_db),
):
    person = service.set_person_status(session, user, person_id, body.is_active)
    return service.person_view(session, user, person)


@router.get(
    "/persons/{person_id}/assignments",
    response_model=PersonAssignmentHistoryOut,
    summary="Kişinin zimmet geçmişini getir",
    description=(
        "Kişinin açık, gecikmiş ve kapanmış tüm zimmetlerini iade geçmişleriyle getirir (FR-22)."
    ),
)
def get_person_assignments(
    person_id: int,
    user: User = Depends(read_assignments),
    session: Session = Depends(get_db),
):
    return service.get_person_assignments(session, person_id, user)


@router.get(
    "/assignments",
    response_model=Page[AssignmentOut],
    summary="Zimmetleri listele",
    description="Zimmet kayıtlarını sayfalı olarak listeler (FR-17).",
)
def list_assignments(
    status_filter: AssignmentStatus | None = Query(None, alias="status"),
    person_id: int | None = Query(None, gt=0),
    equipment_id: int | None = Query(None, gt=0),
    overdue_only: bool = Query(False),
    open_only: bool = Query(False, description="Kapanmamış zimmetler."),
    date_from: date | None = Query(None),
    date_to: date | None = Query(None),
    page: PageParams = Depends(page_params),
    user: User = Depends(read_assignments),
    session: Session = Depends(get_db),
):
    return service.list_assignments(
        session,
        page,
        viewer=user,
        status=status_filter,
        person_id=person_id,
        equipment_id=equipment_id,
        overdue_only=overdue_only,
        open_only=open_only,
        date_from=date_from,
        date_to=date_to,
    )


@router.get(
    "/assignments/{assignment_id}",
    response_model=AssignmentDetailOut,
    summary="Zimmet detayını getir",
    description="Zimmeti ve iade geçmişini getirir (FR-19).",
)
def get_assignment(
    assignment_id: int,
    user: User = Depends(read_assignments),
    session: Session = Depends(get_db),
):
    return service.get_assignment(session, assignment_id, user)


@router.post(
    "/assignments",
    response_model=AssignmentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Zimmet oluştur",
    description="Ekipmanı kişiye tek işlemde zimmetler (FR-17, FR-18).",
)
def create_assignment(
    body: AssignmentCreate,
    user: User = Depends(require_roles(RoleName.YONETICI, RoleName.DEPO_SORUMLUSU)),
    session: Session = Depends(get_db),
):
    return service.create_assignment(session, user, body)


@router.post(
    "/persons/{person_id}/assignment-exceptions",
    response_model=PersonOut,
    summary="Gecikmiş zimmet için istisna tanı",
    description="Yönetici, bir kişi için tek kullanımlık BR-09 istisnası tanır.",
)
def grant_assignment_exception(
    person_id: int,
    body: AssignmentExceptionCreate,
    user: User = Depends(manager_only),
    session: Session = Depends(get_db),
):
    return service.grant_assignment_exception(session, user, person_id, body.reason)


@router.post(
    "/assignments/{assignment_id}/returns",
    response_model=AssignmentReturnResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Zimmet iadesi al",
    description=(
        "Zimmetin tamamını veya bir bölümünü sağlam, hasarlı veya kayıp olarak "
        "iade alır (FR-19, FR-20)."
    ),
)
def create_return(
    assignment_id: int,
    body: AssignmentReturnCreate,
    user: User = Depends(write_persons),
    session: Session = Depends(get_db),
):
    assignment, item, fault_id = service.create_return(session, user, assignment_id, body)
    assignment_view = service.get_assignment(session, assignment.assignment_id, user)
    assignment_view.pop("returns", None)
    return {"assignment": assignment_view, "return": item, "fault_id": fault_id}
