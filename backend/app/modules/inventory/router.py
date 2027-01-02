"""Inventory (categories, equipment, stock movements) - API router.

Owner: Lina (Linassar). Filled by: M2-LIN-02 (categories), M2-LIN-03 (equipment), M2-LIN-04
(stock movements), M2-LIN-06 (list, search, filters).

Paths: /categories, /equipment, /stock-movements (api-contracts §4). This module serves several
resources, so the router has no common prefix: write the full path on each endpoint.
Registered in app/main.py - do not edit main.py; add endpoints only in this file.
Every endpoint declares require_roles(...) or current_user (system-architecture §5).
No DELETE endpoints here; unused records: modules/deletion, #178 (FR-06, BR-15, team policy P-04).
"""

from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.models import RoleName, User
from app.core.pagination import Page, PageParams, page_params
from app.core.rbac import require_roles
from app.modules.inventory import service
from app.modules.inventory.models import Category, EquipmentStatus, MovementType, TrackType
from app.modules.inventory.schemas import (
    CategoryCreate,
    CategoryOut,
    CategoryUpdate,
    EquipmentCreate,
    EquipmentOut,
    EquipmentStatusChange,
    EquipmentUpdate,
    StockMovementCreate,
    StockMovementOut,
    StockMovementResult,
    StockState,
)

router = APIRouter(tags=["Stok Yönetimi"])

# FR-07: the Depo Sorumlusu manages categories. Reading follows api-contracts §4 (all three roles;
# Teknik Personel needs the list for the read-only stock list filter).
category_readers = require_roles(
    RoleName.YONETICI, RoleName.DEPO_SORUMLUSU, RoleName.TEKNIK_PERSONEL
)
depo = require_roles(RoleName.DEPO_SORUMLUSU)
# FR-06: products are read by Y, D, T (api-contracts §4) and managed by the Depo Sorumlusu.
equipment_readers = category_readers
# FR-08: the movement history is read by Y and D (api-contracts §4); only D enters movements.
movement_readers = require_roles(RoleName.YONETICI, RoleName.DEPO_SORUMLUSU)


@router.get(
    "/categories",
    response_model=list[CategoryOut],
    summary="Kategorileri listele",
    description="Tüm ürün kategorileri, ada göre sıralı (FR-07).",
    responses={401: {}, 403: {}},
)
def list_categories(
    _user: User = Depends(category_readers), session: Session = Depends(get_db)
) -> list[Category]:
    return service.list_categories(session)


@router.post(
    "/categories",
    response_model=CategoryOut,
    status_code=status.HTTP_201_CREATED,
    summary="Kategori oluştur",
    description=(
        "Yeni ürün kategorisi ekler (FR-07). Yalnız Depo Sorumlusu. Kategori adı benzersizdir; "
        "büyük/küçük harf Türkçe kurallarla yok sayılır (ör. İp ve ip aynıdır) - aynı ad varsa "
        "409 CONFLICT."
    ),
    responses={400: {}, 401: {}, 403: {}, 409: {}},
)
def create_category(
    body: CategoryCreate, _user: User = Depends(depo), session: Session = Depends(get_db)
) -> Category:
    return service.create_category(session, body)


@router.patch(
    "/categories/{category_id}",
    response_model=CategoryOut,
    summary="Kategoriyi düzenle",
    description=(
        "Kategori adını veya açıklamasını değiştirir; yalnız gönderilen alanlar güncellenir "
        "(FR-07). Yalnız Depo Sorumlusu. Aynı ad başka kategoride varsa 409 CONFLICT. "
        "Kullanılmış kategori silinmez."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def update_category(
    category_id: int,
    body: CategoryUpdate,
    _user: User = Depends(depo),
    session: Session = Depends(get_db),
) -> Category:
    return service.update_category(session, category_id, body)


# --- Equipment (FR-06) ---------------------------------------------------------------------------


@router.get(
    "/equipment",
    response_model=Page[EquipmentOut],
    summary="Ürünleri listele",
    description=(
        "Ürün / Stok Listesi (FR-11). `q` ürün adında veya kategori adında arar; büyük/küçük "
        "harf Türkçe kurallarla yok sayılır (ör. şort → Şort, istanbul → İstanbul). Kategoriye, "
        "stok durumuna (YETERLI, DUSUK, TUKENDI), duruma ve takip türüne göre süzülür; süzgeçler "
        "birlikte kullanılabilir. Sıralama: `name`, `category`, `stock_qty`, `min_stock`, "
        "`faulty_qty`, `status` (azalan için başına `-`). Stok bilgisi depodaki kullanılabilir "
        "miktardır; zimmetteki miktar bu listede yoktur."
    ),
    responses={400: {}, 401: {}, 403: {}},
)
def list_equipment(
    q: str | None = Query(None, max_length=120, description="Ürün veya kategori adında ara."),
    category_id: int | None = Query(None, gt=0, description="Kategori."),
    stock_state: StockState | None = Query(None, description="YETERLI, DUSUK veya TUKENDI."),
    low_stock: bool = Query(False, description="Yalnız minimumda, altında veya tükenmiş ürünler."),
    status_filter: EquipmentStatus | None = Query(None, alias="status", description="Durum kodu."),
    track_type: TrackType | None = Query(None, description="SAYIMLI veya SERINO."),
    sort: str | None = Query(None, description="Sıralama alanı, ör. `name`, `-stock_qty`."),
    page: PageParams = Depends(page_params),
    _user: User = Depends(equipment_readers),
    session: Session = Depends(get_db),
) -> Page[Any]:
    return service.list_equipment(
        session,
        page,
        q=q,
        status=status_filter,
        category_id=category_id,
        track_type=track_type,
        stock_state=stock_state,
        low_stock=low_stock,
        sort=sort,
    )


@router.post(
    "/equipment",
    response_model=EquipmentOut,
    status_code=status.HTTP_201_CREATED,
    summary="Ürün oluştur",
    description=(
        "Sayımlı veya seri numaralı yeni ürün ekler (FR-06). Yalnız Depo Sorumlusu. Minimum stok "
        "0 veya daha büyük tam sayıdır (BR-02). Seri numaralı üründe seri numarası zorunlu ve "
        'benzersizdir (BR-05, aynısı varsa 409 CONFLICT), birim "adet", başlangıç miktarı 0 '
        "veya 1'dir. `initial_qty` > 0 ise aynı işlemde bir Giriş hareketi kaydedilir."
    ),
    responses={400: {}, 401: {}, 403: {}, 409: {}},
)
def create_equipment(
    body: EquipmentCreate, user: User = Depends(depo), session: Session = Depends(get_db)
) -> dict[str, Any]:
    return service.create_equipment(session, user, body)


@router.get(
    "/equipment/{equipment_id}",
    response_model=EquipmentOut,
    summary="Ürün detayı",
    description="Tek ürünün bilgileri, depodaki ve arızalı miktarı, stok durumu (FR-06).",
    responses={401: {}, 403: {}, 404: {}},
)
def get_equipment(
    equipment_id: int,
    _user: User = Depends(equipment_readers),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.get_equipment_detail(session, equipment_id)


@router.patch(
    "/equipment/{equipment_id}",
    response_model=EquipmentOut,
    summary="Ürünü düzenle",
    description=(
        "Ad, kategori, birim veya minimum stok değişir; yalnız gönderilen alanlar güncellenir "
        "(FR-06). Stok miktarı buradan değiştirilemez (`stock_qty` gönderilirse 400); stok "
        "yalnız stok hareketleriyle değişir. Yalnız Depo Sorumlusu."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}},
)
def update_equipment(
    equipment_id: int,
    body: EquipmentUpdate,
    user: User = Depends(depo),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.update_equipment(session, user, equipment_id, body)


@router.patch(
    "/equipment/{equipment_id}/status",
    response_model=EquipmentOut,
    summary="Ürünü pasife al veya aktifleştir",
    description=(
        "Ürünü Pasif veya Aktif yapar (FR-06); kullanılmış ürün silinmez. "
        "Pasif ürün zimmetlenemez. Hurdaya ayrılmış ürünün durumu değiştirilemez "
        "(409, BR-14). Yalnız Depo Sorumlusu."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}, 409: {}},
)
def change_equipment_status(
    equipment_id: int,
    body: EquipmentStatusChange,
    user: User = Depends(depo),
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    return service.change_equipment_status(session, user, equipment_id, body)


# --- Stock movements (FR-08, FR-09, FR-10) -------------------------------------------------------

_DATE_FROM = Query(None, description="Bu günden itibaren (YYYY-AA-GG, İstanbul saati).")
_DATE_TO = Query(None, description="Bu gün dahil (YYYY-AA-GG, İstanbul saati).")
_MOVEMENT_TYPE = Query(None, description="Hareket türü kodu, ör. GIRIS.")


@router.get(
    "/equipment/{equipment_id}/movements",
    response_model=Page[StockMovementOut],
    summary="Ürünün stok hareketleri",
    description=(
        "Tek ürünün hareket geçmişi, en yenisi önce: tür, miktar, kullanıcı, açıklama, tarih "
        "(FR-08). Tarih ve türe göre süzülebilir. Yönetici ve Depo Sorumlusu."
    ),
    responses={400: {}, 401: {}, 403: {}, 404: {}},
)
def list_equipment_movements(
    equipment_id: int,
    date_from: date | None = _DATE_FROM,
    date_to: date | None = _DATE_TO,
    movement_type: MovementType | None = _MOVEMENT_TYPE,
    page: PageParams = Depends(page_params),
    _user: User = Depends(movement_readers),
    session: Session = Depends(get_db),
) -> Page[Any]:
    return service.list_equipment_movements(
        session,
        equipment_id,
        page,
        movement_type=movement_type,
        date_from=date_from,
        date_to=date_to,
    )


@router.get(
    "/stock-movements",
    response_model=Page[StockMovementOut],
    summary="Stok hareketlerini listele",
    description=(
        "Tüm ürünlerin hareket geçmişi, en yenisi önce (FR-08). Ürüne, türe ve tarihe göre "
        "süzülebilir. Hareketler silinmez ve değiştirilmez (BR-15). Yönetici ve Depo Sorumlusu."
    ),
    responses={400: {}, 401: {}, 403: {}},
)
def list_stock_movements(
    equipment_id: int | None = Query(None, gt=0, description="Ürün."),
    movement_type: MovementType | None = _MOVEMENT_TYPE,
    date_from: date | None = _DATE_FROM,
    date_to: date | None = _DATE_TO,
    page: PageParams = Depends(page_params),
    _user: User = Depends(movement_readers),
    session: Session = Depends(get_db),
) -> Page[Any]:
    return service.list_movements(
        session,
        page,
        equipment_id=equipment_id,
        movement_type=movement_type,
        date_from=date_from,
        date_to=date_to,
    )


@router.post(
    "/stock-movements",
    response_model=StockMovementResult,
    status_code=status.HTTP_201_CREATED,
    summary="Stok hareketi kaydet",
    description=(
        "Stok Girişi (GIRIS), Stok Çıkışı (CIKIS) veya Stok Düzeltme (DUZELTME, yön ARTI/EKSI ve "
        "açıklama zorunlu) kaydeder; hareket ve yeni stok aynı işlemde yazılır (FR-08, FR-09). "
        "Mevcut stoktan fazla çıkış 409 BR-01 (FR-10); pasif üründen çıkış 409 FR-06; seri "
        "numaralı üründe stok 1'i aşamaz (409 BR-05). Yalnız Depo Sorumlusu."
    ),
    responses={400: {}, 401: {}, 403: {}, 409: {}},
)
def create_stock_movement(
    body: StockMovementCreate, user: User = Depends(depo), session: Session = Depends(get_db)
) -> dict[str, Any]:
    return service.create_stock_movement(session, user, body)
