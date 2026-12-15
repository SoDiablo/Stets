/** "Stok Durumu" report (UI-4): every product with its stock, minimum stock and status. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { formatNumber } from '../../shared/format'
import {
  equipmentStatusLabel,
  equipmentStatusTone,
  stockStateLabel,
  stockStateTone,
  type StockState,
} from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Select } from '../../shared/ui/Field'
import { CellText, type Column } from '../../shared/ui/Table'
import { SearchInput, Toolbar } from '../../shared/ui/Toolbar'
import { exportFilters, reportKeys, reportsApi, type Equipment, type StockFilters } from './api'
import { ExportButtons, ReportResult } from './ReportResult'
import styles from './Reports.module.css'

const NO_FILTERS: StockFilters = { q: '', category_id: '', stock_state: '', page: 1 }
const STOCK_STATES = Object.keys(stockStateLabel) as StockState[]
const STALE = 5 * 60 * 1000

const columns: Column<Equipment>[] = [
  {
    key: 'name',
    header: 'Ürün',
    render: (item) => <CellText main={item.name} sub={item.serial_no ?? undefined} />,
  },
  { key: 'category', header: 'Kategori', render: (item) => item.category.category_name },
  {
    key: 'stock',
    header: 'Stok',
    align: 'num',
    render: (item) => `${formatNumber(item.stock_qty)} ${item.unit}`,
  },
  {
    key: 'min',
    header: 'Min. stok',
    align: 'num',
    render: (item) => `${formatNumber(item.min_stock)} ${item.unit}`,
  },
  {
    key: 'faulty',
    header: 'Arızalı',
    align: 'num',
    render: (item) =>
      item.faulty_qty > 0 ? (
        `${formatNumber(item.faulty_qty)} ${item.unit}`
      ) : (
        <span className={styles.muted}>—</span>
      ),
  },
  {
    key: 'stock_state',
    header: 'Stok durumu',
    render: (item) => (
      <Badge tone={stockStateTone[item.stock_state]}>{stockStateLabel[item.stock_state]}</Badge>
    ),
  },
  {
    key: 'status',
    header: 'Durum',
    render: (item) => (
      <Badge tone={equipmentStatusTone[item.status]}>{equipmentStatusLabel[item.status]}</Badge>
    ),
  },
]

export function StockReport() {
  const [filters, setFilters] = useState(NO_FILTERS)
  const [searchKey, setSearchKey] = useState(0)
  const stock = useQuery({
    queryKey: reportKeys.stock(filters),
    queryFn: ({ signal }) => reportsApi.stock(filters, signal),
    placeholderData: keepPreviousData,
  })
  const categories = useQuery({
    queryKey: reportKeys.categories,
    queryFn: ({ signal }) => reportsApi.categories(signal),
    staleTime: STALE,
  })
  const set = (change: Partial<StockFilters>) =>
    setFilters((current) => ({ ...current, ...change, page: change.page ?? 1 }))

  return (
    <>
      <Toolbar>
        <SearchInput
          key={searchKey}
          label="Ürün ara"
          placeholder="Ürün veya kategori ara"
          onSearch={(q) => set({ q })}
        />
        <Select
          aria-label="Kategori"
          value={filters.category_id}
          onChange={(event) => set({ category_id: event.target.value })}
        >
          <option value="">Tüm kategoriler</option>
          {(categories.data ?? []).map((category) => (
            <option key={category.category_id} value={category.category_id}>
              {category.category_name}
            </option>
          ))}
        </Select>
        <Select
          aria-label="Stok durumu"
          value={filters.stock_state}
          onChange={(event) => set({ stock_state: event.target.value as StockState | '' })}
        >
          <option value="">Tüm stok durumları</option>
          {STOCK_STATES.map((state) => (
            <option key={state} value={state}>
              {stockStateLabel[state]}
            </option>
          ))}
        </Select>
        <ExportButtons tab="stok" filters={exportFilters.stok(filters)} />
      </Toolbar>
      <ReportResult
        query={stock}
        columns={columns}
        rowKey={(item) => item.equipment_id}
        caption="Stok durumu raporu"
        ofNoun="üründen"
        noun="ürün"
        emptyTitle="Ürün yok"
        emptyText="Stok Yönetimi ekranında eklenen ürünler burada listelenir."
        filtered={filters.q !== '' || filters.category_id !== '' || filters.stock_state !== ''}
        onClear={() => {
          setFilters(NO_FILTERS)
          setSearchKey((key) => key + 1)
        }}
        onPageChange={(page) => set({ page })}
      />
    </>
  )
}
