/** "Zimmetler" report (UI-4): assignments in a date range, by person and status. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { formatDate, formatDateTime, formatNumber } from '../../shared/format'
import {
  assignmentStatusLabel,
  assignmentStatusTone,
  type AssignmentStatus,
} from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Select } from '../../shared/ui/Field'
import type { Column } from '../../shared/ui/Table'
import { Toolbar } from '../../shared/ui/Toolbar'
import {
  invalidRange,
  exportFilters,
  reportKeys,
  reportsApi,
  type Assignment,
  type AssignmentReportFilters,
} from './api'
import { DateRange, PlainCell, ExportButtons, ReportResult } from './ReportResult'
import styles from './Reports.module.css'

const NO_FILTERS: AssignmentReportFilters = {
  date_from: '',
  date_to: '',
  person_id: '',
  status: '',
  page: 1,
}
const STATUSES = Object.keys(assignmentStatusLabel) as AssignmentStatus[]
const STALE = 5 * 60 * 1000

/** A calendar date ("2026-12-08") or a timestamp, shown the way the API sent it. */
function when(value: string | null) {
  if (!value) return <span className={styles.muted}>—</span>
  return (
    <span className={styles.nowrap}>
      {value.includes('T') ? formatDateTime(value) : formatDate(value)}
    </span>
  )
}

const columns: Column<Assignment>[] = [
  { key: 'person', header: 'Kişi', render: (row) => <strong>{row.person.full_name}</strong> },
  {
    key: 'product',
    header: 'Ürün',
    render: (row) => (
      <PlainCell main={row.equipment.name} sub={row.equipment.serial_no ?? undefined} />
    ),
  },
  {
    key: 'quantity',
    header: 'Miktar',
    align: 'num',
    render: (row) => (
      <PlainCell
        main={`${formatNumber(row.quantity)} adet`}
        sub={
          row.returned_qty > 0 && row.open_qty > 0
            ? `${formatNumber(row.open_qty)} adet açık`
            : undefined
        }
      />
    ),
  },
  { key: 'issue', header: 'Veriliş', render: (row) => when(row.issue_date) },
  { key: 'due', header: 'Son iade', render: (row) => when(row.due_date) },
  { key: 'return', header: 'İade', render: (row) => when(row.return_date) },
  {
    key: 'status',
    header: 'Durum',
    render: (row) => {
      const status = row.status as AssignmentStatus
      return (
        <Badge tone={assignmentStatusTone[status] ?? 'neutral'}>
          {assignmentStatusLabel[status] ?? row.status}
        </Badge>
      )
    },
  },
]

export function AssignmentReport() {
  const [filters, setFilters] = useState(NO_FILTERS)
  const assignments = useQuery({
    queryKey: reportKeys.assignments(filters),
    queryFn: ({ signal }) => reportsApi.assignments(filters, signal),
    placeholderData: keepPreviousData,
    enabled: !invalidRange(filters.date_from, filters.date_to),
  })
  const persons = useQuery({
    queryKey: reportKeys.persons,
    queryFn: ({ signal }) => reportsApi.persons(signal),
    staleTime: STALE,
  })
  const set = (change: Partial<AssignmentReportFilters>) =>
    setFilters((current) => ({ ...current, ...change, page: change.page ?? 1 }))

  return (
    <>
      <Toolbar>
        <DateRange from={filters.date_from} to={filters.date_to} onChange={set} />
        <Select
          aria-label="Kişi"
          value={filters.person_id}
          onChange={(event) => set({ person_id: event.target.value })}
        >
          <option value="">Tüm kişiler</option>
          {(persons.data ?? []).map((person) => (
            <option key={person.person_id} value={person.person_id}>
              {person.full_name}
            </option>
          ))}
        </Select>
        <Select
          aria-label="Zimmet durumu"
          value={filters.status}
          onChange={(event) => set({ status: event.target.value as AssignmentStatus | '' })}
        >
          <option value="">Tüm durumlar</option>
          {STATUSES.map((status) => (
            <option key={status} value={status}>
              {assignmentStatusLabel[status]}
            </option>
          ))}
        </Select>
        <ExportButtons
          tab="zimmetler"
          filters={exportFilters.zimmetler(filters)}
          disabled={invalidRange(filters.date_from, filters.date_to)}
        />
      </Toolbar>
      <ReportResult
        query={assignments}
        columns={columns}
        rowKey={(row) => row.assignment_id}
        caption="Zimmet raporu"
        ofNoun="zimmetten"
        noun="zimmet"
        emptyTitle="Zimmet kaydı yok"
        emptyText="Zimmet / İade ekranında verilen ekipmanlar burada listelenir."
        filtered={
          filters.date_from !== '' ||
          filters.date_to !== '' ||
          filters.person_id !== '' ||
          filters.status !== ''
        }
        onClear={() => setFilters(NO_FILTERS)}
        onPageChange={(page) => set({ page })}
        range={{ from: filters.date_from, to: filters.date_to }}
      />
    </>
  )
}
