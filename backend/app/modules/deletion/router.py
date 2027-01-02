"""Safe delete of records that were never used (#178). Owner: Kusai. Yönetici only.

The rules are in `core/deletion.py` and next to each record's own service.
"""

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core import deletion
from app.core.database import get_db
from app.core.deletion import Kind
from app.core.models import RoleName, User
from app.core.rbac import require_roles

router = APIRouter(prefix="/records", tags=["Kayıt Silme"])

yonetici = require_roles(RoleName.YONETICI)


@router.get(
    "/{kind}/deletable",
    response_model=list[int],
    summary="Silinebilecek kayıtlar",
    description="Verilen kayıtlardan hiç kullanılmamış olanların numaraları.",
    responses={400: {}, 401: {}, 403: {}},
)
def list_deletable(
    kind: Kind,
    ids: list[int] = Query(min_length=1, max_length=100),
    _user: User = Depends(yonetici),
    session: Session = Depends(get_db),
) -> list[int]:
    return deletion.deletable_ids(session, kind, ids)


@router.delete(
    "/{kind}/{record_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Kullanılmamış kaydı sil",
    description=(
        "Yalnız hiç kullanılmamış kayıt silinir; kullanılmışsa 409 döner. Silinen kaydın bir "
        "kopyası denetim günlüğünde kalır."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def remove_record(
    kind: Kind,
    record_id: int,
    user: User = Depends(yonetici),
    session: Session = Depends(get_db),
) -> None:
    deletion.remove_unused(session, user, kind, record_id)
