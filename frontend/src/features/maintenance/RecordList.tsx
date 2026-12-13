/**
 * Maintenance history (FR-31, FR-32): Bakım & Onarım → Bakım Kayıtları (all facilities and
 * equipment) and Saha Detay → Bakım Geçmişi (one facility). Newest first; filtered by date range
 * and maintenance type. Records are read-only (BR-15): no edit or delete action exists.
 * Owner: Hilana (hilananassar) — [F3] #19.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { ApiError } from '../../shared/api/client'
import { formatDate, formatNumber } from '../../shared/format'
import { maintenanceTypeLabel } from '../../shared/labels/tr'
import { DateInput, Select } from '../../shared/ui/Field'
import { ClipboardIcon } from '../../shared/ui/icons'
import { EmptyState, ErrorState, NoResults, Skeleton } from '../../shared/ui/States'
import { CellText, Pagination, Table, type Column } from '../../shared/ui/Table'
import {
  MAINTENANCE_TYPES,
  PAGE_SIZE,
  maintenanceApi,
  maintenanceKeys,
  recordTypeLabel,
  type MaintenanceRecord,
  type RecordFilters,
} from './api'
import styles from './Maintenance.module.css'

export interface RecordFilterFieldsProps {
  filters: RecordFilters
  onChange: (change: Partial<RecordFilters>) => void
}

/** Date range and type filters (FR-31); goes inside a <Toolbar>. */
export function RecordFilterFields({ filters, onChange }: RecordFilterFieldsProps) {
  return (
    <>
      <label className={styles.inlineField}>
        <span>Başlangıç</span>
        <DateInput
          aria-label="Başlangıç tarihi"
          value={filters.dateFrom}
          max={filters.dateTo || undefined}
          onChange={(event) => onChange({ dateFrom: event.target.value })}
        />
      </label>
      <label className={styles.inlineField}>
        <span>Bitiş</span>
        <DateInput
          aria-label="Bitiş tarihi"
          value={filters.dateTo}
          min={filters.dateFrom || undefined}
          onChange={(event) => onChange({ dateTo: event.target.value })}
        />
      </label>
      <Select
        aria-label="İşlem türü"
        name="record_type"
        value={filters.maintenanceType}
        onChange={(event) => onChange({ maintenanceType: event.target.value })}
      >
        <option value="">Tüm işlemler</option>
        {MAINTENANCE_TYPES.map((type) => (
          <option key={type} value={type}>
            {maintenanceTypeLabel[type]}
          </option>
        ))}
      </Select>
    </>
  )
}

export interface RecordListProps {
  filters: RecordFilters
  onPageChange: (page: number) => void
  /** Hide the Saha / Ekipman column (Saha Detay shows one facility). */
  hideTarget?: boolean
  filtersActive?: boolean
  onClearFilters?: () => void
  emptyAction?: ReactNode
}

export function RecordList({
  filters,
  onPageChange,
  hideTarget = false,
  filtersActive = false,
  onClearFilters,
  emptyAction,
}: RecordListProps) {
  const records = useQuery({
    queryKey: maintenanceKeys.records(filters),
    queryFn: ({ signal }) => maintenanceApi.listRecords(filters, signal),
    placeholderData: keepPreviousData,
  })

  const columns: Column<MaintenanceRecord>[] = [
    { key: 'date', header: 'Tarih', render: (row) => formatDate(row.maintenance_date) },
  ]
  if (!hideTarget) {
    columns.push({
      key: 'target',
      header: 'Saha / Ekipman',
      render: (row) =>
        row.equipment_id !== null ? (
          <CellText
            main={row.equipment_name ?? `Ekipman #${row.equipment_id}`}
            sub={row.serial_no ? `Seri No: ${row.serial_no} · ekipman` : 'ekipman'}
          />
        ) : (
          <CellText main={row.facility_name ?? '—'} />
        ),
    })
  }
  columns.push(
    { key: 'type', header: 'İşlem', render: (row) => recordTypeLabel(row.maintenance_type) },
    { key: 'materials', header: 'Kullanılan malzeme', render: (row) => row.materials_used ?? '—' },
    {
      key: 'duration',
      header: 'Süre',
      align: 'num',
      render: (row) => (row.duration_min != null ? `${formatNumber(row.duration_min)} dk` : '—'),
    },
    { key: 'notes', header: 'Notlar', render: (row) => row.notes ?? '—' },
    { key: 'performer', header: 'Yapan', render: (row) => row.performed_by_name },
  )

  if (records.isPending) return <Skeleton lines={4} label="Bakım kayıtları yükleniyor" />
  if (records.isError) {
    return (
      <ErrorState onRetry={() => void records.refetch()}>
        {records.error instanceof ApiError ? records.error.message : undefined}
      </ErrorState>
    )
  }
  const data = records.data
  if (data.items.length === 0 && filtersActive && onClearFilters) {
    return <NoResults noun="bakım kaydı" onClear={onClearFilters} />
  }
  if (data.items.length === 0) {
    return (
      <EmptyState icon={<ClipboardIcon />} title="Bakım kaydı yok" level={3} action={emptyAction}>
        Yapılan bakım ve onarımlar "Bakım Kaydı Ekle" ile kaydedildiğinde burada görünür.
      </EmptyState>
    )
  }
  return (
    <div aria-busy={records.isFetching || undefined} className={styles.results}>
      <Table
        columns={columns}
        rows={data.items}
        rowKey={(row) => row.record_id}
        caption="Bakım kayıtları"
      />
      <Pagination
        total={data.total}
        page={data.page}
        pageSize={PAGE_SIZE}
        ofNoun="kayıttan"
        onPageChange={onPageChange}
      />
    </div>
  )
}
