/**
 * Ürün / Stok Listesi - screen 9.3, route /stok.
 * Owner: Lina (Linassar). Filled by: M2-LIN-02 (tabs), M2-LIN-03 (this table, add, edit,
 * passivate), M2-LIN-04 (stock entry / exit actions), M2-LIN-06 (search and filters).
 *
 * Every role reads the list (Teknik Personel read-only); only the Depo Sorumlusu adds, edits and
 * makes products passive (FR-06). "Pasife Al" replaces the trash icon (D-14); the
 * Yönetici may delete a product that was never used (#178).
 * The stock figures are the usable warehouse stock and the faulty units; quantities assigned to
 * people are not part of this screen (integration-map §1).
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Minus } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { formatNumber } from '../../shared/format'
import { usePermission } from '../../shared/hooks/useAuth'
import { stockStateLabel } from '../../shared/labels/tr'
import { Button, IconButton } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Checkbox, Select } from '../../shared/ui/Field'
import { EditIcon, EmptyBoxIcon, PlusIcon } from '../../shared/ui/icons'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, NoResults, Skeleton } from '../../shared/ui/States'
import { CellText, Pagination, Table, type Column } from '../../shared/ui/Table'
import { SearchInput, Toolbar } from '../../shared/ui/Toolbar'
import { useDeletable } from '../records/deletable'
import { DeleteRecord } from '../records/DeleteRecord'
import {
  PAGE_SIZE,
  STOCK_STATES,
  categoriesApi,
  equipmentApi,
  inventoryKeys,
  type Equipment,
  type EquipmentFilters,
  type ManualMovementType,
} from './api'
import { EquipmentFormModal } from './EquipmentFormModal'
import { EquipmentStateBadge, PassivateDialog, StatusAction } from './equipment-status'
import { InventoryTabs } from './InventoryTabs'
import { StockMovementModal } from './StockMovementModal'
import styles from './Inventory.module.css'

type FormTarget = { mode: 'create' } | { mode: 'edit'; equipment: Equipment }
type MovementTarget = { equipment: Equipment; movementType: ManualMovementType }

const NO_FILTERS: EquipmentFilters = {
  page: 1,
  q: '',
  category_id: '',
  stock_state: '',
  passive: false,
}

export function InventoryPage() {
  const { hasRole } = usePermission()
  const canManage = hasRole('DEPO_SORUMLUSU')
  // From the dashboard: ?durum=AZALAN, ?islem=giris
  const [params] = useSearchParams()
  const [filters, setFilters] = useState<EquipmentFilters>(() => ({
    ...NO_FILTERS,
    stock_state: params.get('durum') === 'AZALAN' ? 'AZALAN' : '',
  }))
  // Changing the key clears the search box when "Filtreleri Temizle" is used.
  const [searchKey, setSearchKey] = useState(0)
  const [formTarget, setFormTarget] = useState<FormTarget | null>(null)
  const [passivating, setPassivating] = useState<Equipment | null>(null)
  const [moving, setMoving] = useState<MovementTarget | null>(null)

  const equipment = useQuery({
    queryKey: inventoryKeys.equipmentList(filters),
    queryFn: ({ signal }) => equipmentApi.list(filters, signal),
    placeholderData: keepPreviousData,
  })
  const deletable = useDeletable(
    'equipment',
    equipment.data?.items.map((item) => item.equipment_id),
  )
  // Every role may read categories (api-contracts §4); used for the "Tüm Kategoriler" filter.
  const categories = useQuery({
    queryKey: inventoryKeys.categories,
    queryFn: ({ signal }) => categoriesApi.list(signal),
  })

  // Filters apply at once and always start again from page 1 (design reference §4 Toolbar).
  const update = (change: Partial<EquipmentFilters>) =>
    setFilters((current) => ({ ...current, page: 1, ...change }))
  const filtersActive = filters.q !== '' || filters.category_id !== '' || filters.stock_state !== ''
  const clearFilters = () => {
    setFilters(NO_FILTERS)
    setSearchKey((key) => key + 1)
  }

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

  if (deletable.size > 0) {
    columns.push({
      key: 'delete',
      header: 'İşlemler',
      align: 'actions',
      render: (item) => (
        <DeleteRecord
          kind="equipment"
          id={item.equipment_id}
          name={item.name}
          listKey={inventoryKeys.all}
          deletable={deletable}
        />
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
  } else if (data && data.items.length === 0 && filtersActive) {
    body = <NoResults query={filters.q || undefined} noun="ürün" onClear={clearFilters} />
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
          onPageChange={(page) => setFilters((current) => ({ ...current, page }))}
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
        <InventoryTabs active="urunler">
          <Toolbar>
            <SearchInput
              key={searchKey}
              label="Ürün ara"
              placeholder="Ürün adı veya kategori ara"
              onSearch={(q) => update({ q })}
            />
            <Select
              aria-label="Kategori"
              value={filters.category_id}
              onChange={(event) => update({ category_id: event.target.value })}
            >
              <option value="">Tüm Kategoriler</option>
              {categories.data?.map((category) => (
                <option key={category.category_id} value={String(category.category_id)}>
                  {category.category_name}
                </option>
              ))}
            </Select>
            <Select
              aria-label="Stok durumu"
              value={filters.stock_state}
              onChange={(event) =>
                update({ stock_state: event.target.value as EquipmentFilters['stock_state'] })
              }
            >
              <option value="">Tüm Durumlar</option>
              <option value="AZALAN">Minimumda, altında veya tükendi</option>
              {STOCK_STATES.map((state) => (
                <option key={state} value={state}>
                  {stockStateLabel[state]}
                </option>
              ))}
            </Select>
            <Checkbox
              label="Pasif ve hurdaları göster"
              checked={filters.passive}
              onChange={(event) => update({ passive: event.target.checked })}
            />
          </Toolbar>
          {canManage && params.get('islem') === 'giris' ? (
            <InlineAlert tone="info" title="Stok girişi: ">
              ürünü arayın ve satırındaki "+" düğmesine basın.
            </InlineAlert>
          ) : null}
          {body}
        </InventoryTabs>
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
