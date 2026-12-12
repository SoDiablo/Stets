/**
 * Movement history list (FR-08): filters (type, date range) + table + pagination. Used by the
 * Stok Hareketleri tab (all products) and Ürün Detayı (one product).
 * Owner: Lina (Linassar) - [L4] #12.
 *
 * Quantities are shown with the sign of their effect on the usable stock (D-04): Giriş, İade and
 * Onarım add, Çıkış and Zimmet take away, Düzeltme follows its direction. Arıza and Hurda change
 * the faulty stock and are shown without a sign.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError } from '../../shared/api/client'
import { formatDateTime } from '../../shared/format'
import { movementTypeLabel, type MovementType } from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { DateInput, Select } from '../../shared/ui/Field'
import { ClockIcon } from '../../shared/ui/icons'
import { EmptyState, ErrorState, NoResults, Skeleton } from '../../shared/ui/States'
import { CellText, Pagination, Table, type Column } from '../../shared/ui/Table'
import type { Tone } from '../../shared/ui/tone'
import { Toolbar } from '../../shared/ui/Toolbar'
import {
  PAGE_SIZE,
  inventoryKeys,
  movementsApi,
  type MovementFilters,
  type StockMovement,
} from './api'
import { signedQuantity } from './movement-schema'
import styles from './Inventory.module.css'

const MOVEMENT_TYPES = Object.keys(movementTypeLabel) as MovementType[]

const MOVEMENT_TONE: Record<MovementType, Tone> = {
  GIRIS: 'success',
  IADE: 'success',
  ONARIM: 'success',
  CIKIS: 'info',
  ZIMMET: 'info',
  DUZELTME: 'neutral',
  ARIZA: 'warning',
  HURDA: 'danger',
}

const NO_FILTERS: MovementFilters = { page: 1, movement_type: '', date_from: '', date_to: '' }

export interface MovementListProps {
  /** One product's history; omitted for all products. */
  equipmentId?: number
  caption: string
}

export function MovementList({ equipmentId, caption }: MovementListProps) {
  const [filters, setFilters] = useState<MovementFilters>(NO_FILTERS)
  const forOne = equipmentId !== undefined

  const movements = useQuery({
    queryKey: forOne
      ? inventoryKeys.equipmentMovements(equipmentId, filters)
      : inventoryKeys.movementList(filters),
    queryFn: ({ signal }) =>
      forOne
        ? movementsApi.forEquipment(equipmentId, filters, signal)
        : movementsApi.list(filters, signal),
    placeholderData: keepPreviousData,
  })

  const update = (change: Partial<MovementFilters>) =>
    setFilters((current) => ({ ...current, page: 1, ...change }))
  const filtersActive =
    filters.movement_type !== '' || filters.date_from !== '' || filters.date_to !== ''

  const columns: Column<StockMovement>[] = [
    { key: 'date', header: 'Tarih', render: (row) => formatDateTime(row.movement_date) },
  ]
  if (!forOne) {
    columns.push({ key: 'product', header: 'Ürün', render: (row) => row.equipment_name })
  }
  columns.push(
    {
      key: 'type',
      header: 'Hareket',
      render: (row) => (
        <Badge tone={MOVEMENT_TONE[row.movement_type]}>
          {movementTypeLabel[row.movement_type]}
        </Badge>
      ),
    },
    {
      key: 'quantity',
      header: 'Miktar',
      align: 'num',
      render: (row) => `${signedQuantity(row)} ${row.unit}`,
    },
    { key: 'user', header: 'Kullanıcı', render: (row) => row.user_name },
    {
      key: 'note',
      header: 'Açıklama',
      render: (row) => <CellText main={row.note ?? '—'} />,
    },
  )

  const data = movements.data
  let body
  if (movements.isPending) {
    body = <Skeleton lines={5} label="Hareketler yükleniyor" />
  } else if (movements.isError) {
    body = (
      <ErrorState onRetry={() => void movements.refetch()}>
        {movements.error instanceof ApiError ? movements.error.message : undefined}
      </ErrorState>
    )
  } else if (data && data.items.length === 0 && filtersActive) {
    body = <NoResults noun="hareket" onClear={() => setFilters(NO_FILTERS)} />
  } else if (data && data.items.length === 0) {
    body = (
      <EmptyState icon={<ClockIcon />} title="Henüz stok hareketi yok" level={3}>
        Stok girişi, çıkışı ve düzeltmeleri burada listelenir.
      </EmptyState>
    )
  } else if (data) {
    body = (
      <div aria-busy={movements.isFetching || undefined} className={styles.results}>
        <Table
          columns={columns}
          rows={data.items}
          rowKey={(row) => row.movement_id}
          caption={caption}
        />
        <Pagination
          total={data.total}
          page={data.page}
          pageSize={PAGE_SIZE}
          ofNoun="hareketten"
          onPageChange={(page) => setFilters((current) => ({ ...current, page }))}
        />
      </div>
    )
  }

  return (
    <>
      <Toolbar>
        <Select
          aria-label="Hareket türü"
          value={filters.movement_type}
          onChange={(event) => update({ movement_type: event.target.value as MovementType | '' })}
        >
          <option value="">Tüm Hareketler</option>
          {MOVEMENT_TYPES.map((type) => (
            <option key={type} value={type}>
              {movementTypeLabel[type]}
            </option>
          ))}
        </Select>
        <DateInput
          aria-label="Başlangıç tarihi"
          className={styles.dateFilter}
          value={filters.date_from}
          max={filters.date_to || undefined}
          onChange={(event) => update({ date_from: event.target.value })}
        />
        <DateInput
          aria-label="Bitiş tarihi"
          className={styles.dateFilter}
          value={filters.date_to}
          min={filters.date_from || undefined}
          onChange={(event) => update({ date_to: event.target.value })}
        />
      </Toolbar>
      {body}
    </>
  )
}
