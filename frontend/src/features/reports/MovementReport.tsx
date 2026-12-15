/**
 * "Stok Hareketleri" report (UI-4): movements in a date range, by product and type.
 *
 * /stock-movements has no category filter (Lina's module), so "Kategori" narrows the "Ürün"
 * select and the API is called with the chosen product. With a category but no product the
 * list asks for a product instead of showing every category's movements.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { formatDateTime } from '../../shared/format'
import { movementTypeLabel, type MovementType } from '../../shared/labels/tr'
import { Select } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import type { Column } from '../../shared/ui/Table'
import { Toolbar } from '../../shared/ui/Toolbar'
import { signedQuantity } from '../inventory/movement-schema'
import {
  invalidRange,
  exportFilters,
  reportKeys,
  reportsApi,
  type MovementReportFilters,
  type StockMovement,
} from './api'
import { DateRange, ExportButtons, ReportResult } from './ReportResult'
import styles from './Reports.module.css'

const NO_FILTERS: MovementReportFilters = {
  date_from: '',
  date_to: '',
  category_id: '',
  equipment_id: '',
  movement_type: '',
  page: 1,
}
const MOVEMENT_TYPES = Object.keys(movementTypeLabel) as MovementType[]
const STALE = 5 * 60 * 1000

/** "+" or "-" colours the quantity the way the Stock screen signs it (D-04). */
function signClass(signed: string): string | undefined {
  if (signed.startsWith('+')) return styles.plus
  if (signed.startsWith('-')) return styles.minus
  return undefined
}

const columns: Column<StockMovement>[] = [
  {
    key: 'date',
    header: 'Tarih',
    render: (movement) => (
      <span className={styles.nowrap}>{formatDateTime(movement.movement_date)}</span>
    ),
  },
  {
    key: 'product',
    header: 'Ürün',
    render: (movement) => <strong>{movement.equipment_name}</strong>,
  },
  {
    key: 'type',
    header: 'Hareket türü',
    render: (movement) => movementTypeLabel[movement.movement_type] ?? movement.movement_type,
  },
  {
    key: 'quantity',
    header: 'Miktar',
    align: 'num',
    render: (movement) => {
      const signed = signedQuantity(movement)
      return <span className={signClass(signed)}>{`${signed} ${movement.unit}`}</span>
    },
  },
  { key: 'user', header: 'Kullanıcı', render: (movement) => movement.user_name },
  {
    key: 'note',
    header: 'Not',
    render: (movement) =>
      movement.note ? (
        <span className={styles.note}>{movement.note}</span>
      ) : (
        <span className={styles.muted}>—</span>
      ),
  },
]

export function MovementReport() {
  const [filters, setFilters] = useState(NO_FILTERS)
  const needsProduct = filters.category_id !== '' && filters.equipment_id === ''
  const movements = useQuery({
    queryKey: reportKeys.movements(filters),
    queryFn: ({ signal }) => reportsApi.movements(filters, signal),
    placeholderData: keepPreviousData,
    enabled: !needsProduct && !invalidRange(filters.date_from, filters.date_to),
  })
  const categories = useQuery({
    queryKey: reportKeys.categories,
    queryFn: ({ signal }) => reportsApi.categories(signal),
    staleTime: STALE,
  })
  const products = useQuery({
    queryKey: reportKeys.products,
    queryFn: ({ signal }) => reportsApi.products(signal),
    staleTime: STALE,
  })
  const productOptions = (products.data ?? []).filter(
    (product) =>
      filters.category_id === '' || String(product.category.category_id) === filters.category_id,
  )
  const set = (change: Partial<MovementReportFilters>) =>
    setFilters((current) => ({ ...current, ...change, page: change.page ?? 1 }))

  return (
    <>
      <Toolbar>
        <DateRange from={filters.date_from} to={filters.date_to} onChange={set} />
        <Select
          aria-label="Kategori"
          value={filters.category_id}
          onChange={(event) => set({ category_id: event.target.value, equipment_id: '' })}
        >
          <option value="">Tüm kategoriler</option>
          {(categories.data ?? []).map((category) => (
            <option key={category.category_id} value={category.category_id}>
              {category.category_name}
            </option>
          ))}
        </Select>
        <Select
          aria-label="Ürün"
          value={filters.equipment_id}
          onChange={(event) => set({ equipment_id: event.target.value })}
        >
          <option value="">{filters.category_id === '' ? 'Tüm ürünler' : 'Ürün seçin'}</option>
          {productOptions.map((product) => (
            <option key={product.equipment_id} value={product.equipment_id}>
              {product.serial_no ? `${product.name} (${product.serial_no})` : product.name}
            </option>
          ))}
        </Select>
        <Select
          aria-label="Hareket türü"
          value={filters.movement_type}
          onChange={(event) => set({ movement_type: event.target.value as MovementType | '' })}
        >
          <option value="">Tüm hareket türleri</option>
          {MOVEMENT_TYPES.map((type) => (
            <option key={type} value={type}>
              {movementTypeLabel[type]}
            </option>
          ))}
        </Select>
        <ExportButtons
          tab="hareketler"
          filters={exportFilters.hareketler(filters)}
          disabled={needsProduct || invalidRange(filters.date_from, filters.date_to)}
        />
      </Toolbar>
      {needsProduct ? (
        <div className={styles.notice}>
          <InlineAlert tone="info" title="Ürün seçin. " role="status">
            Hareketler ürün bazında listelenir; kategori, ürün listesini daraltır.
          </InlineAlert>
        </div>
      ) : (
        <ReportResult
          query={movements}
          columns={columns}
          rowKey={(movement) => movement.movement_id}
          caption="Stok hareketleri raporu"
          ofNoun="hareketten"
          noun="hareket"
          emptyTitle="Stok hareketi yok"
          emptyText="Stok girişi, çıkışı, zimmet ve iade hareketleri burada listelenir."
          filtered={
            filters.date_from !== '' ||
            filters.date_to !== '' ||
            filters.equipment_id !== '' ||
            filters.movement_type !== ''
          }
          onClear={() => setFilters(NO_FILTERS)}
          onPageChange={(page) => set({ page })}
          range={{ from: filters.date_from, to: filters.date_to }}
        />
      )}
    </>
  )
}
