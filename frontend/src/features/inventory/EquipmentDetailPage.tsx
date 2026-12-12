/**
 * Ürün Detayı - route /stok/urunler/:id (FR-06). Owner: Lina (Linassar) - [L3] #11.
 *
 * Shows the usable warehouse stock, the minimum, the faulty units, the stock state and the
 * status. It never shows quantities assigned to people: they belong to the assignments module
 * (integration-map §1). [L4] #12 adds Stok Girişi / Çıkışı / Düzeltme (Depo Sorumlusu) and the
 * product's movement history (Yönetici and Depo Sorumlusu, FR-08).
 */
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useParams } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { formatNumber } from '../../shared/format'
import { usePermission } from '../../shared/hooks/useAuth'
import { stockStateLabel, trackTypeLabel } from '../../shared/labels/tr'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { EditIcon } from '../../shared/ui/icons'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import { equipmentApi, inventoryKeys, type Equipment, type ManualMovementType } from './api'
import { EquipmentFormModal } from './EquipmentFormModal'
import { EquipmentStateBadge, PassivateDialog, StatusAction } from './equipment-status'
import { MovementList } from './MovementList'
import { StockMovementModal } from './StockMovementModal'
import styles from './Inventory.module.css'

const BREADCRUMB = [{ label: 'Stok Yönetimi', to: '/stok' }, { label: 'Ürün Detayı' }]

export function EquipmentDetailPage() {
  const { id } = useParams()
  const equipmentId = Number(id)
  const validId = Number.isInteger(equipmentId) && equipmentId > 0
  const { hasRole } = usePermission()
  const canManage = hasRole('DEPO_SORUMLUSU')
  const canReadMovements = hasRole('DEPO_SORUMLUSU', 'YONETICI')
  const [editing, setEditing] = useState(false)
  const [passivating, setPassivating] = useState<Equipment | null>(null)
  const [moving, setMoving] = useState<ManualMovementType | null>(null)

  const detail = useQuery({
    queryKey: inventoryKeys.equipmentDetail(equipmentId),
    queryFn: ({ signal }) => equipmentApi.get(equipmentId, signal),
    enabled: validId,
  })

  if (
    !validId ||
    (detail.isError && detail.error instanceof ApiError && detail.error.status === 404)
  ) {
    return (
      <Page title="Ürün bulunamadı" breadcrumb={BREADCRUMB}>
        <Card>
          <EmptyState title="Ürün bulunamadı">
            Aradığınız ürün kayıtlı değil. Ürün / Stok Listesi'nden bir ürün seçin.
          </EmptyState>
        </Card>
      </Page>
    )
  }
  if (detail.isPending) {
    return (
      <Page title="Ürün Detayı" breadcrumb={BREADCRUMB}>
        <Card padded>
          <Skeleton lines={6} label="Ürün yükleniyor" />
        </Card>
      </Page>
    )
  }
  if (detail.isError) {
    return (
      <Page title="Ürün Detayı" breadcrumb={BREADCRUMB}>
        <Card>
          <ErrorState title="Ürün yüklenemedi" onRetry={() => void detail.refetch()}>
            {detail.error instanceof ApiError ? detail.error.message : undefined}
          </ErrorState>
        </Card>
      </Page>
    )
  }

  const equipment = detail.data
  const editable = canManage && equipment.status !== 'HURDA'
  return (
    <Page
      title={equipment.name}
      breadcrumb={BREADCRUMB}
      actions={
        canManage ? (
          <>
            {editable ? (
              <>
                <Button variant="secondary" onClick={() => setMoving('GIRIS')}>
                  Stok Girişi
                </Button>
                <Button
                  variant="secondary"
                  disabled={equipment.stock_qty === 0 || equipment.status !== 'AKTIF'}
                  onClick={() => setMoving('CIKIS')}
                >
                  Stok Çıkışı
                </Button>
                <Button variant="secondary" onClick={() => setMoving('DUZELTME')}>
                  Stok Düzeltme
                </Button>
                <Button variant="secondary" icon={<EditIcon />} onClick={() => setEditing(true)}>
                  Düzenle
                </Button>
              </>
            ) : null}
            <StatusAction equipment={equipment} onPassivate={setPassivating} />
          </>
        ) : undefined
      }
    >
      <Card padded>
        <div className={styles.detailHead}>
          <EquipmentStateBadge equipment={equipment} />
          {equipment.has_open_low_stock_alert ? (
            <span className={styles.note}>Açık düşük stok uyarısı var.</span>
          ) : null}
        </div>
        <dl className={styles.kv}>
          <div>
            <dt>Kategori</dt>
            <dd>{equipment.category.category_name}</dd>
          </div>
          <div>
            <dt>Takip türü</dt>
            <dd>{trackTypeLabel[equipment.track_type]}</dd>
          </div>
          <div>
            <dt>Seri numarası</dt>
            <dd>{equipment.serial_no ?? '—'}</dd>
          </div>
          <div>
            <dt>Birim</dt>
            <dd>{equipment.unit}</dd>
          </div>
          <div>
            <dt>Depodaki stok</dt>
            <dd className={styles.figure}>
              {formatNumber(equipment.stock_qty)} {equipment.unit}
            </dd>
          </div>
          <div>
            <dt>Minimum stok</dt>
            <dd className={styles.figure}>
              {formatNumber(equipment.min_stock)} {equipment.unit}
            </dd>
          </div>
          <div>
            <dt>Arızalı</dt>
            <dd className={styles.figure}>
              {formatNumber(equipment.faulty_qty)} {equipment.unit}
            </dd>
          </div>
          <div>
            <dt>Stok durumu</dt>
            <dd>{stockStateLabel[equipment.stock_state]}</dd>
          </div>
        </dl>
        <p className={styles.note}>
          Depodaki stok kullanılabilir miktardır; arızalı adetler bu sayıya dahil değildir.
        </p>
      </Card>

      {canReadMovements ? (
        <Card title="Hareket Geçmişi" className={styles.history}>
          <MovementList equipmentId={equipment.equipment_id} caption="Ürünün stok hareketleri" />
        </Card>
      ) : null}

      {editing ? (
        <EquipmentFormModal equipment={equipment} onClose={() => setEditing(false)} />
      ) : null}
      {moving ? (
        <StockMovementModal
          key={moving}
          equipment={equipment}
          movementType={moving}
          onClose={() => setMoving(null)}
        />
      ) : null}
      {passivating ? (
        <PassivateDialog equipment={passivating} onClose={() => setPassivating(null)} />
      ) : null}
    </Page>
  )
}
