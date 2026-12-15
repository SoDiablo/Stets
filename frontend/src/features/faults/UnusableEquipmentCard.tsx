/**
 * "Kullanılamaz Ekipmanlar" card of Arıza Takibi (UI-3). Owner of the screen: Hilana.
 * Same card layout as "Arıza Listesi": title, shared toolbar (search + reason), table with
 * Ürün, Kategori, Miktar, Neden (Badge) and İlgili arıza ("Arıza #1" opens the fault detail).
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Fragment, useState } from 'react'
import { ApiError } from '../../shared/api/client'
import { formatNumber } from '../../shared/format'
import type { Tone } from '../../shared/ui/tone'
import { Badge } from '../../shared/ui/Badge'
import { Card } from '../../shared/ui/Card'
import { Select } from '../../shared/ui/Field'
import { EmptyState, ErrorState, NoResults, Skeleton } from '../../shared/ui/States'
import { Pagination, Table, type Column } from '../../shared/ui/Table'
import { SearchInput, Toolbar } from '../../shared/ui/Toolbar'
import { PAGE_SIZE, faultKeys, faultsApi, type UnusableEquipment } from './api'
import styles from './Faults.module.css'

type Reason = UnusableEquipment['reason']

const REASON_LABEL: Record<Reason, string> = {
  arizali: 'Arızalı',
  hurdaya_ayrilmis: 'Hurda',
  pasif: 'Pasif',
}
const REASON_TONE: Record<Reason, Tone> = {
  arizali: 'danger',
  hurdaya_ayrilmis: 'warning',
  pasif: 'neutral',
}
const REASONS = Object.keys(REASON_LABEL) as Reason[]

/** "2 adet" (the faulty units of a faulty product, otherwise its stock) or the serial no. */
function unusableQuantity(item: UnusableEquipment): string {
  if (item.serial_no) return item.serial_no
  const quantity = item.reason === 'arizali' ? item.faulty_qty : item.stock_qty
  return `${formatNumber(quantity)} adet`
}

export interface UnusableEquipmentCardProps {
  onOpenFault: (faultId: number) => void
}

const NO_FILTERS = { q: '', reason: '', page: 1 }

export function UnusableEquipmentCard({ onOpenFault }: UnusableEquipmentCardProps) {
  const [filters, setFilters] = useState(NO_FILTERS)
  // Remounts the search box when the filters are cleared from the "no results" state.
  const [searchKey, setSearchKey] = useState(0)
  const unusable = useQuery({
    queryKey: faultKeys.unusable(filters),
    queryFn: ({ signal }) => faultsApi.unusable(filters, signal),
    placeholderData: keepPreviousData,
  })
  const filtered = filters.q !== '' || filters.reason !== ''

  const columns: Column<UnusableEquipment>[] = [
    { key: 'name', header: 'Ürün', render: (item) => <strong>{item.name}</strong> },
    { key: 'category', header: 'Kategori', render: (item) => item.category.category_name },
    { key: 'quantity', header: 'Miktar', render: (item) => unusableQuantity(item) },
    {
      key: 'reason',
      header: 'Neden',
      render: (item) => <Badge tone={REASON_TONE[item.reason]}>{REASON_LABEL[item.reason]}</Badge>,
    },
    {
      key: 'faults',
      header: 'İlgili arıza',
      render: (item) =>
        item.fault_ids.length === 0 ? (
          <span className={styles.muted}>—</span>
        ) : (
          item.fault_ids.map((id, index) => (
            <Fragment key={id}>
              {index > 0 ? ', ' : null}
              <button type="button" className={styles.linkButton} onClick={() => onOpenFault(id)}>
                Arıza #{id}
              </button>
            </Fragment>
          ))
        ),
    },
  ]

  const data = unusable.data
  let body
  if (unusable.isPending) {
    body = <Skeleton lines={3} label="Kullanılamaz ekipmanlar yükleniyor" />
  } else if (unusable.isError) {
    body = (
      <ErrorState onRetry={() => void unusable.refetch()}>
        {unusable.error instanceof ApiError ? unusable.error.message : undefined}
      </ErrorState>
    )
  } else if (data && data.items.length === 0 && filtered) {
    body = (
      <NoResults
        noun="ekipman"
        onClear={() => {
          setFilters(NO_FILTERS)
          setSearchKey((key) => key + 1)
        }}
      />
    )
  } else if (data && data.items.length === 0) {
    body = (
      <EmptyState title="Kullanılamaz ekipman yok" level={3}>
        Arızalı, hurdaya ayrılmış veya pasif ekipman bulunmuyor.
      </EmptyState>
    )
  } else if (data) {
    body = (
      <div aria-busy={unusable.isFetching || undefined} className={styles.results}>
        <Table
          columns={columns}
          rows={data.items}
          rowKey={(item) => item.equipment_id}
          caption="Kullanılamaz ekipman listesi"
        />
        <Pagination
          total={data.total}
          page={data.page}
          pageSize={PAGE_SIZE}
          ofNoun="ekipmandan"
          onPageChange={(page) => setFilters((current) => ({ ...current, page }))}
        />
      </div>
    )
  }

  return (
    <Card>
      <div className={styles.listHead}>
        <h2 className={styles.cardTitle}>Kullanılamaz Ekipmanlar</h2>
      </div>
      <Toolbar>
        <SearchInput
          key={searchKey}
          label="Kullanılamaz ekipman ara"
          placeholder="Ürün ara"
          onSearch={(q) => setFilters((current) => ({ ...current, q, page: 1 }))}
        />
        <Select
          aria-label="Kullanılamaz ekipman nedeni"
          value={filters.reason}
          onChange={(event) =>
            setFilters((current) => ({ ...current, reason: event.target.value, page: 1 }))
          }
        >
          <option value="">Tüm nedenler</option>
          {REASONS.map((reason) => (
            <option key={reason} value={reason}>
              {REASON_LABEL[reason]}
            </option>
          ))}
        </Select>
      </Toolbar>
      {body}
    </Card>
  )
}
