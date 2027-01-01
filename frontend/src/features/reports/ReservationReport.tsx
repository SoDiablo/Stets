/** "Randevular" report (P3-L5): reservations in a date range, by area and status. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import {
  reservationStatusLabel,
  reservationStatusTone,
  type ReservationStatus,
} from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Select } from '../../shared/ui/Field'
import type { Column } from '../../shared/ui/Table'
import { Toolbar } from '../../shared/ui/Toolbar'
import { isSupportArea } from '../facilities/area-types'
import { slotText } from '../reservations/dates'
import {
  exportFilters,
  invalidRange,
  reportKeys,
  reportsApi,
  type ReservationReportFilters,
  type ReservationReportRow,
} from './api'
import { DateRange, ExportButtons, ReportResult } from './ReportResult'
import styles from './Reports.module.css'

const NO_FILTERS: ReservationReportFilters = {
  date_from: '',
  date_to: '',
  facility_id: '',
  status: '',
  page: 1,
}
const STATUSES = Object.keys(reservationStatusLabel) as ReservationStatus[]
const STALE = 5 * 60 * 1000

const columns: Column<ReservationReportRow>[] = [
  { key: 'area', header: 'Alan', render: (row) => <strong>{row.facility_name}</strong> },
  { key: 'member', header: 'Üye', render: (row) => row.member_name },
  {
    key: 'time',
    header: 'Tarih ve Saat',
    render: (row) => <span className={styles.nowrap}>{slotText(row)}</span>,
  },
  {
    key: 'status',
    header: 'Durum',
    render: (row) => (
      <Badge tone={reservationStatusTone[row.status]}>{reservationStatusLabel[row.status]}</Badge>
    ),
  },
]

export function ReservationReport() {
  const [filters, setFilters] = useState(NO_FILTERS)
  const reservations = useQuery({
    queryKey: reportKeys.reservations(filters),
    queryFn: ({ signal }) => reportsApi.reservations(filters, signal),
    placeholderData: keepPreviousData,
    enabled: !invalidRange(filters.date_from, filters.date_to),
  })
  const facilities = useQuery({
    queryKey: reportKeys.facilities,
    queryFn: ({ signal }) => reportsApi.facilities(signal),
    staleTime: STALE,
  })
  const set = (change: Partial<ReservationReportFilters>) =>
    setFilters((current) => ({ ...current, ...change, page: change.page ?? 1 }))

  return (
    <>
      <Toolbar>
        <DateRange from={filters.date_from} to={filters.date_to} onChange={set} />
        <Select
          aria-label="Alan"
          value={filters.facility_id}
          onChange={(event) => set({ facility_id: event.target.value })}
        >
          <option value="">Tüm alanlar</option>
          {(facilities.data ?? [])
            .filter((facility) => !isSupportArea(facility.area_type))
            .map((facility) => (
              <option key={facility.facility_id} value={facility.facility_id}>
                {facility.name}
              </option>
            ))}
        </Select>
        <Select
          aria-label="Randevu durumu"
          value={filters.status}
          onChange={(event) => set({ status: event.target.value as ReservationStatus | '' })}
        >
          <option value="">Tüm durumlar</option>
          {STATUSES.map((status) => (
            <option key={status} value={status}>
              {reservationStatusLabel[status]}
            </option>
          ))}
        </Select>
        <ExportButtons
          tab="randevular"
          filters={exportFilters.randevular(filters)}
          disabled={invalidRange(filters.date_from, filters.date_to)}
        />
      </Toolbar>
      <ReportResult
        query={reservations}
        columns={columns}
        rowKey={(row) => row.reservation_id}
        caption="Randevu raporu"
        ofNoun="randevudan"
        noun="randevu"
        emptyTitle="Randevu yok"
        emptyText="Oluşturulan randevular burada listelenir."
        filtered={
          filters.date_from !== '' ||
          filters.date_to !== '' ||
          filters.facility_id !== '' ||
          filters.status !== ''
        }
        onClear={() => setFilters(NO_FILTERS)}
        onPageChange={(page) => set({ page })}
        range={{ from: filters.date_from, to: filters.date_to }}
      />
    </>
  )
}
