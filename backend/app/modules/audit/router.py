from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import RoleName, User
from app.core.pagination import Page, PageParams, page_params
from app.core.rbac import require_roles
from app.modules.audit import service
from app.modules.audit.schemas import AuditLogOut

router = APIRouter(tags=["Denetim Kayıtları"])
yonetici = require_roles(RoleName.YONETICI)


@router.get(
    "/audit-logs",
    response_model=Page[AuditLogOut],
    summary="Denetim kayıtlarını listele",
    responses={401: {}, 403: {}},
)
def list_audit_logs(
    user_id: int | None = Query(None, gt=0),
    action: str | None = Query(None, max_length=60),
    entity_type: str | None = Query(None, max_length=60),
    entity_id: int | None = Query(None, gt=0),
    date_from: datetime | None = Query(None),
    date_to: datetime | None = Query(None),
    page: PageParams = Depends(page_params),
    _user: User = Depends(yonetici),
    session: Session = Depends(get_db),
) -> Page[Any]:
    return service.list_audit_logs(
        session,
        page,
        user_id=user_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        date_from=date_from,
        date_to=date_to,
    )
