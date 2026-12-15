/** "Bakım" report (UI-4): maintenance and repair records in a date range, by facility. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { formatDate, formatNumber } from '../../shared/format'
import { Select } from '../../shared/ui/Field'
import { CellText, type Column } from '../../shared/ui/Table'
import { Toolbar } from '../../shared/ui/Toolbar'
import { recordTypeLabel } from '../maintenance/api'
import {
  invalidRange,
  exportFilters,
  reportKeys,
  reportsApi,
  type MaintenanceRecord,
  type MaintenanceReportFilters,
} from './api'
import { DateRange, PlainCell, ExportButtons, ReportResult } from './ReportResult'
import styles from './Reports.module.css'

const NO_FILTERS: MaintenanceReportFilters = {
  date_from: '',
  date_to: '',
  facility_id: '',
  page: 1,
}
const STALE = 5 * 60 * 1000

const columns: Column<MaintenanceRecord>[] = [
  {
    key: 'date',
    header: 'Tarih',
    render: (record) => (
      <span className={styles.nowrap}>{formatDate(record.maintenance_date)}</span>
    ),
  },
  {
    key: 'target',
    header: 'Saha / Ekipman',
    render: (record) =>
      record.facility_name ? (
        <CellText main={record.facility_name} sub="Saha" />
      ) : (
        <CellText
          main={record.equipment_name ?? '—'}
          sub={record.serial_no ? `Ekipman · ${record.serial_no}` : 'Ekipman'}
        />
      ),
  },
  {
    key: 'type',
    header: 'Bakım türü',
    render: (record) => recordTypeLabel(record.maintenance_type),
  },
  {
    key: 'duration',
    header: 'Süre',
    align: 'num',
    render: (record) =>
      record.duration_min === null ? (
        <span className={styles.muted}>—</span>
      ) : (
        `${formatNumber(record.duration_min)} dk`
      ),
  },
  { key: 'by', header: 'Yapan', render: (record) => record.performed_by_name },
  {
    key: 'notes',
    header: 'Malzeme / Not',
    render: (record) =>
      record.materials_used || record.notes ? (
        <PlainCell
          main={record.notes ?? record.materials_used}
          sub={record.notes ? (record.materials_used ?? undefined) : undefined}
        />
      ) : (
        <span className={styles.muted}>—</span>
      ),
  },
]

export function MaintenanceReport() {
  const [filters, setFilters] = useState(NO_FILTERS)
  const records = useQuery({
    queryKey: reportKeys.maintenance(filters),
    queryFn: ({ signal }) => reportsApi.maintenance(filters, signal),
    placeholderData: keepPreviousData,
    enabled: !invalidRange(filters.date_from, filters.date_to),
  })
  const facilities = useQuery({
    queryKey: reportKeys.facilities,
    queryFn: ({ signal }) => reportsApi.facilities(signal),
    staleTime: STALE,
  })
  const set = (change: Partial<MaintenanceReportFilters>) =>
    setFilters((current) => ({ ...current, ...change, page: change.page ?? 1 }))

  return (
    <>
      <Toolbar>
        <DateRange from={filters.date_from} to={filters.date_to} onChange={set} />
        <Select
          aria-label="Saha"
          value={filters.facility_id}
          onChange={(event) => set({ facility_id: event.target.value })}
        >
          <option value="">Tüm sahalar</option>
          {(facilities.data ?? []).map((facility) => (
            <option key={facility.facility_id} value={facility.facility_id}>
              {facility.name}
            </option>
          ))}
        </Select>
        <ExportButtons
          tab="bakim"
          filters={exportFilters.bakim(filters)}
          disabled={invalidRange(filters.date_from, filters.date_to)}
        />
      </Toolbar>
      <ReportResult
        query={records}
        columns={columns}
        rowKey={(record) => record.record_id}
        caption="Bakım raporu"
        ofNoun="kayıttan"
        noun="bakım kaydı"
        emptyTitle="Bakım kaydı yok"
        emptyText="Bakım & Onarım ekranında girilen kayıtlar burada listelenir."
        filtered={filters.date_from !== '' || filters.date_to !== '' || filters.facility_id !== ''}
        onClear={() => setFilters(NO_FILTERS)}
        onPageChange={(page) => set({ page })}
        range={{ from: filters.date_from, to: filters.date_to }}
      />
    </>
  )
}
