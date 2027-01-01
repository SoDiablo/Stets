/** "Abonelikler" report (P3-L5): subscriptions by type, state, payment status and end date. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { formatDate, formatNumber } from '../../shared/format'
import {
  paymentStatusLabel,
  paymentStatusTone,
  subscriptionStateLabel,
  subscriptionStateTone,
  subscriptionTypeLabel,
  type PaymentStatus,
  type SubscriptionState,
  type SubscriptionType,
} from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Select } from '../../shared/ui/Field'
import type { Column } from '../../shared/ui/Table'
import { Toolbar } from '../../shared/ui/Toolbar'
import {
  exportFilters,
  invalidRange,
  reportKeys,
  reportsApi,
  type SubscriptionReportFilters,
  type SubscriptionReportRow,
} from './api'
import { DateRange, ExportButtons, ReportResult } from './ReportResult'
import styles from './Reports.module.css'

const NO_FILTERS: SubscriptionReportFilters = {
  subscription_type: '',
  state: '',
  payment_status: '',
  ends_from: '',
  ends_to: '',
  page: 1,
}
const TYPES = Object.keys(subscriptionTypeLabel) as SubscriptionType[]
const STATES = Object.keys(subscriptionStateLabel) as SubscriptionState[]
const PAYMENTS = Object.keys(paymentStatusLabel) as PaymentStatus[]

const none = <span className={styles.muted}>—</span>

const columns: Column<SubscriptionReportRow>[] = [
  { key: 'member', header: 'Üye', render: (row) => <strong>{row.member_name}</strong> },
  { key: 'type', header: 'Tür', render: (row) => subscriptionTypeLabel[row.subscription_type] },
  { key: 'area', header: 'Alan', render: (row) => row.facility_name ?? none },
  {
    key: 'dates',
    header: 'Tarihler',
    render: (row) => (
      <>
        <span className={styles.nowrap}>{formatDate(row.starts_on)} –</span>{' '}
        <span className={styles.nowrap}>{formatDate(row.ends_on)}</span>
      </>
    ),
  },
  {
    key: 'hours',
    header: 'Kalan saat',
    align: 'num',
    render: (row) => (row.remaining_hours === null ? none : formatNumber(row.remaining_hours)),
  },
  {
    key: 'state',
    header: 'Durum',
    render: (row) => (
      <Badge tone={subscriptionStateTone[row.state]}>{subscriptionStateLabel[row.state]}</Badge>
    ),
  },
  {
    key: 'payment',
    header: 'Ödeme',
    render: (row) => (
      <Badge tone={paymentStatusTone[row.payment_status]}>
        {paymentStatusLabel[row.payment_status]}
      </Badge>
    ),
  },
]

export function SubscriptionReport() {
  const [filters, setFilters] = useState(NO_FILTERS)
  const subscriptions = useQuery({
    queryKey: reportKeys.subscriptions(filters),
    queryFn: ({ signal }) => reportsApi.subscriptions(filters, signal),
    placeholderData: keepPreviousData,
    enabled: !invalidRange(filters.ends_from, filters.ends_to),
  })
  const set = (change: Partial<SubscriptionReportFilters>) =>
    setFilters((current) => ({ ...current, ...change, page: change.page ?? 1 }))

  return (
    <>
      <Toolbar>
        <Select
          aria-label="Abonelik türü"
          value={filters.subscription_type}
          onChange={(event) =>
            set({ subscription_type: event.target.value as SubscriptionType | '' })
          }
        >
          <option value="">Tüm türler</option>
          {TYPES.map((type) => (
            <option key={type} value={type}>
              {subscriptionTypeLabel[type]}
            </option>
          ))}
        </Select>
        <Select
          aria-label="Abonelik durumu"
          value={filters.state}
          onChange={(event) => set({ state: event.target.value as SubscriptionState | '' })}
        >
          <option value="">Tüm durumlar</option>
          {STATES.map((state) => (
            <option key={state} value={state}>
              {subscriptionStateLabel[state]}
            </option>
          ))}
        </Select>
        <Select
          aria-label="Ödeme durumu"
          value={filters.payment_status}
          onChange={(event) => set({ payment_status: event.target.value as PaymentStatus | '' })}
        >
          <option value="">Tüm ödemeler</option>
          {PAYMENTS.map((status) => (
            <option key={status} value={status}>
              {paymentStatusLabel[status]}
            </option>
          ))}
        </Select>
        <DateRange
          label="Bitiş"
          from={filters.ends_from}
          to={filters.ends_to}
          onChange={({ date_from, date_to }) => set({ ends_from: date_from, ends_to: date_to })}
        />
        <ExportButtons
          tab="abonelikler"
          filters={exportFilters.abonelikler(filters)}
          disabled={invalidRange(filters.ends_from, filters.ends_to)}
        />
      </Toolbar>
      <ReportResult
        query={subscriptions}
        columns={columns}
        rowKey={(row) => row.subscription_id}
        caption="Abonelik raporu"
        ofNoun="abonelikten"
        noun="abonelik"
        emptyTitle="Abonelik yok"
        emptyText="Üyelere tanımlanan abonelikler burada listelenir."
        filtered={
          filters.subscription_type !== '' ||
          filters.state !== '' ||
          filters.payment_status !== '' ||
          filters.ends_from !== '' ||
          filters.ends_to !== ''
        }
        onClear={() => setFilters(NO_FILTERS)}
        onPageChange={(page) => set({ page })}
        range={{ from: filters.ends_from, to: filters.ends_to }}
      />
    </>
  )
}
