/**
 * Ürün / Stok Listesi - screen 9.3, route /stok.
 * Owner: Lina (Linassar). Filled by: M2-LIN-02 (tabs), M2-LIN-03 (this table, add, edit,
 * passivate), M2-LIN-04 (stock entry / exit actions), M2-LIN-06 (search and filters).
 *
 * Every role reads the list (Teknik Personel read-only); only the Depo Sorumlusu adds, edits and
 * makes products passive (FR-06). No delete: "Pasife Al" replaces the trash icon (D-14).
 * The stock figures are the usable warehouse stock and the faulty units; quantities assigned to
 * people are not part of this screen (integration-map §1).
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Minus } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { formatNumber } from '../../shared/format'
import { usePermission } from '../../shared/hooks/useAuth'
import { Button, IconButton } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { EditIcon, EmptyBoxIcon, PlusIcon } from '../../shared/ui/icons'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import { CellText, Pagination, Table, type Column } from '../../shared/ui/Table'
import {
  PAGE_SIZE,
  equipmentApi,
  inventoryKeys,
  type Equipment,
  type ManualMovementType,
} from './api'
import { EquipmentFormModal } from './EquipmentFormModal'
import { EquipmentStateBadge, PassivateDialog, StatusAction } from './equipment-status'
import { InventoryTabs } from './InventoryTabs'
import { StockMovementModal } from './StockMovementModal'
import styles from './Inventory.module.css'

type FormTarget = { mode: 'create' } | { mode: 'edit'; equipment: Equipment }
type MovementTarget = { equipment: Equipment; movementType: ManualMovementType }

export function InventoryPage() {
  const { hasRole } = usePermission()
  const canManage = hasRole('DEPO_SORUMLUSU')
  const [page, setPage] = useState(1)
  const [formTarget, setFormTarget] = useState<FormTarget | null>(null)
  const [passivating, setPassivating] = useState<Equipment | null>(null)
  const [moving, setMoving] = useState<MovementTarget | null>(null)

  const equipment = useQuery({
    queryKey: inventoryKeys.equipmentList({ page }),
    queryFn: ({ signal }) => equipmentApi.list({ page }, signal),
    placeholderData: keepPreviousData,
  })

  const openCreate = () => setFormTarget({ mode: 'create' })

  const columns: Column<Equipment>[] = [
    {
      key: 'name',
      header: 'Ürün Adı',
      render: (item) => (
        <CellText
          main={
            <Link className={styles.link} to={`/stok/urunler/${item.equipment_id}`}>
              {item.name}
            </Link>
          }
          sub={item.serial_no ? `Seri No: ${item.serial_no}` : undefined}
        />
      ),
    },
    { key: 'category', header: 'Kategori', render: (item) => item.category.category_name },
    {
      key: 'stock',
      header: 'Stok',
      align: 'num',
      render: (item) => formatNumber(item.stock_qty),
    },
    {
      key: 'min',
      header: 'Min. Stok',
      align: 'num',
      render: (item) => formatNumber(item.min_stock),
    },
    {
      key: 'faulty',
      header: 'Arızalı',
      align: 'num',
      render: (item) => formatNumber(item.faulty_qty),
    },
    { key: 'state', header: 'Durum', render: (item) => <EquipmentStateBadge equipment={item} /> },
  ]
  if (canManage) {
    columns.push({
      key: 'actions',
      header: 'İşlemler',
      align: 'actions',
      render: (item) => (
        <span className={styles.actions}>
          {item.status !== 'HURDA' ? (
            <>
              <IconButton
                label={`${item.name}: stok girişi`}
                onClick={() => setMoving({ equipment: item, movementType: 'GIRIS' })}
              >
                <PlusIcon />
              </IconButton>
              {/* No exit from an empty or passive product (FR-10, FR-06). */}
              <IconButton
                label={`${item.name}: stok çıkışı`}
                disabled={item.stock_qty === 0 || item.status !== 'AKTIF'}
                onClick={() => setMoving({ equipment: item, movementType: 'CIKIS' })}
              >
                <Minus size={18} strokeWidth={2} aria-hidden="true" />
              </IconButton>
              <IconButton
                label={`${item.name}: düzenle`}
                onClick={() => setFormTarget({ mode: 'edit', equipment: item })}
              >
                <EditIcon />
              </IconButton>
            </>
          ) : null}
          <StatusAction equipment={item} onPassivate={setPassivating} compact />
        </span>
      ),
    })
  }

  const data = equipment.data
  let body
  if (equipment.isPending) {
    body = <Skeleton lines={6} label="Ürünler yükleniyor" />
  } else if (equipment.isError) {
    body = (
      <ErrorState onRetry={() => void equipment.refetch()}>
        {equipment.error instanceof ApiError ? equipment.error.message : undefined}
      </ErrorState>
    )
  } else if (data && data.items.length === 0) {
    body = (
      <EmptyState
        icon={<EmptyBoxIcon />}
        title="Henüz ürün yok"
        action={
          canManage ? (
            <Button icon={<PlusIcon />} onClick={openCreate}>
              Yeni Ürün Ekle
            </Button>
          ) : undefined
        }
      >
        {canManage
          ? 'İlk ürünü ekleyerek stok takibine başlayın.'
          : 'Ürünler Depo Sorumlusu tarafından eklendiğinde burada görünür.'}
      </EmptyState>
    )
  } else if (data) {
    body = (
      <div aria-busy={equipment.isFetching || undefined} className={styles.results}>
        <Table
          columns={columns}
          rows={data.items}
          rowKey={(item) => item.equipment_id}
          caption="Ürün listesi"
        />
        <Pagination
          total={data.total}
          page={data.page}
          pageSize={PAGE_SIZE}
          ofNoun="üründen"
          onPageChange={setPage}
        />
      </div>
    )
  }

  return (
    <Page
      title="Ürün / Stok Listesi"
      breadcrumb={[{ label: 'Stok Yönetimi' }, { label: 'Ürün Listesi' }]}
      actions={
        canManage ? (
          <Button icon={<PlusIcon />} onClick={openCreate}>
            Yeni Ürün Ekle
          </Button>
        ) : undefined
      }
      wide
    >
      <Card>
        <InventoryTabs active="urunler">{body}</InventoryTabs>
      </Card>

      {formTarget ? (
        <EquipmentFormModal
          key={formTarget.mode === 'edit' ? formTarget.equipment.equipment_id : 'new'}
          equipment={formTarget.mode === 'edit' ? formTarget.equipment : undefined}
          onClose={() => setFormTarget(null)}
        />
      ) : null}

      {passivating ? (
        <PassivateDialog
          key={passivating.equipment_id}
          equipment={passivating}
          onClose={() => setPassivating(null)}
        />
      ) : null}

      {moving ? (
        <StockMovementModal
          key={`${moving.equipment.equipment_id}-${moving.movementType}`}
          equipment={moving.equipment}
          movementType={moving.movementType}
          onClose={() => setMoving(null)}
        />
      ) : null}
    </Page>
  )
}
