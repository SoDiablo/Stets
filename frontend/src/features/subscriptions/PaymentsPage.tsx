/** Ödemeler — /odemeler (#175): who paid, who owes. Yönetici and Teknik Personel. Reads again every
 * 30 seconds and after every action; the polling does not keep the session open. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { formatDate, formatDateTime, formatNumber, formatPhone } from '../../shared/format'
import { usePermission } from '../../shared/hooks/useAuth'
import { paymentMethodLabel, paymentStateLabel } from '../../shared/labels/tr'
import { Button } from '../../shared/ui/Button'
import { Card, StatCard } from '../../shared/ui/Card'
import { Select } from '../../shared/ui/Field'
import { CalendarIcon, ClipboardIcon, ClockIcon, WarningIcon } from '../../shared/ui/icons'
import { Money } from '../../shared/ui/Money'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, NoResults, Skeleton } from '../../shared/ui/States'
import { CellText, Pagination, Table, type Column } from '../../shared/ui/Table'
import { SearchInput, Toolbar } from '../../shared/ui/Toolbar'
import { invalidRange } from '../reports/api'
import { DateRange, ExportButtons } from '../reports/ReportResult'
import { planTitle } from './labels'
import {
  NO_PAYMENT_FILTERS,
  paymentKeys,
  paymentsApi,
  type PaymentFilter,
  type PaymentFilters,
  type PaymentOverview,
} from './payment-api'
import { CorrectionDialog, PaymentDialog } from './PaymentDialogs'
import { PaymentStateBadge } from './PaymentStateBadge'
import { plansApi, planKeys } from './plan-api'
import styles from './Subscriptions.module.css'
import { errorText } from './use-subscription-action'

const REFRESH_MS = 30_000
const STATES: Record<PaymentFilter, string> = {
  ODENMEDI: 'Ödemesi bekleyenler (tümü)',
  ...paymentStateLabel,
}
/** "Son güncelleme: 14:05:09" */
const clock = new Intl.DateTimeFormat('tr-TR', {
  timeZone: 'Europe/Istanbul',
  timeStyle: 'medium',
})

function when(row: PaymentOverview): string {
  if (row.days_late) return `${row.days_late} gün gecikti`
  if (row.days_since_start < 0) return `${-row.days_since_start} gün sonra başlar`
  return row.days_since_start === 0 ? 'Bugün başladı' : `${row.days_since_start} gün önce başladı`
}

type Dialog = { kind: 'pay' | 'correct'; id: number } | null

export function PaymentsPage() {
  // The dashboard card opens the page with ?durum=ODENMEDI.
  const [params] = useSearchParams()
  const [filters, setFilters] = useState<PaymentFilters>(() => {
    const wanted = params.get('durum') ?? ''
    return { ...NO_PAYMENT_FILTERS, state: wanted in STATES ? (wanted as PaymentFilter) : '' }
  })
  const [page, setPage] = useState(1)
  const [searchKey, setSearchKey] = useState(0)
  const [dialog, setDialog] = useState<Dialog>(null)
  const isManager = usePermission().hasRole('YONETICI')
  const backwards = invalidRange(filters.starts_from, filters.starts_to)
  const change = (next: Partial<PaymentFilters>) => {
    setFilters((current) => ({ ...current, ...next }))
    setPage(1)
  }
  const clear = () => {
    change(NO_PAYMENT_FILTERS)
    setSearchKey((key) => key + 1)
  }
  const list = useQuery({
    queryKey: paymentKeys.list(filters, page),
    queryFn: ({ signal }) => paymentsApi.list(filters, page, signal),
    placeholderData: keepPreviousData,
    refetchInterval: REFRESH_MS,
    enabled: !backwards,
  })
  const summary = useQuery({
    queryKey: paymentKeys.summary,
    queryFn: ({ signal }) => paymentsApi.summary(signal),
    refetchInterval: REFRESH_MS,
  })
  const plans = useQuery({
    queryKey: planKeys.list(false),
    queryFn: ({ signal }) => plansApi.list(false, signal),
  })

  const columns: Column<PaymentOverview>[] = [
    {
      key: 'member',
      header: 'Üye',
      render: (row) => (
        <CellText
          main={row.member_name}
          sub={row.member_phone ? formatPhone(row.member_phone) : row.member_email}
        />
      ),
    },
    {
      key: 'plan',
      header: 'Plan ve dönem',
      render: (row) => (
        <CellText
          main={planTitle(row)}
          sub={`${formatDate(row.starts_on)} – ${formatDate(row.ends_on)}`}
        />
      ),
    },
    {
      key: 'price',
      header: 'Fiyat',
      align: 'num',
      render: (row) => (row.price === null ? '—' : <Money value={row.price} />),
    },
    {
      key: 'paid',
      header: 'Ödenen',
      align: 'num',
      render: (row) => <Money value={row.paid_total} />,
    },
    {
      key: 'remaining',
      header: 'Kalan',
      align: 'num',
      render: (row) =>
        row.remaining_amount === null ? '—' : <Money value={row.remaining_amount} />,
    },
    {
      key: 'state',
      header: 'Durum',
      render: (row) => (
        <CellText main={<PaymentStateBadge state={row.payment_state} />} sub={when(row)} />
      ),
    },
    {
      key: 'last',
      header: 'Son ödeme',
      render: (row) =>
        row.last_paid_at && row.last_method ? (
          <CellText
            main={formatDateTime(row.last_paid_at)}
            sub={paymentMethodLabel[row.last_method]}
          />
        ) : (
          '—'
        ),
    },
    {
      key: 'actions',
      header: 'İşlemler',
      align: 'actions',
      render: (row) => (
        <>
          {row.price !== null && row.payment_state !== 'ODENDI' ? (
            <Button
              variant="secondary"
              aria-label={`${row.member_name}: ödeme kaydet`}
              onClick={() => setDialog({ kind: 'pay', id: row.subscription_id })}
            >
              Ödeme Kaydet
            </Button>
          ) : null}
          {isManager && Number(row.paid_total) > 0 ? (
            <Button
              variant="ghost"
              aria-label={`${row.member_name}: ödemeyi düzelt`}
              onClick={() => setDialog({ kind: 'correct', id: row.subscription_id })}
            >
              Düzelt
            </Button>
          ) : null}
          <Link
            className={styles.openLink}
            to={`/abonelikler?kayit=${row.subscription_id}`}
            aria-label={`${row.member_name}: aboneliği aç`}
          >
            Aç
          </Link>
        </>
      ),
    },
  ]

  let body
  if (backwards) {
    body = <p className={styles.empty}>Bitiş tarihi başlangıçtan önce olamaz.</p>
  } else if (list.isPending) {
    body = <Skeleton lines={6} label="Ödemeler yükleniyor" />
  } else if (list.isError) {
    body = <ErrorState onRetry={() => void list.refetch()}>{errorText(list.error)}</ErrorState>
  } else if (list.data.items.length === 0) {
    body = Object.values(filters).some(Boolean) ? (
      <NoResults query={filters.q} noun="abonelik" onClear={clear} />
    ) : (
      <EmptyState title="Henüz abonelik yok">
        Abonelik tanımlandığında fiyatı ve ödemeleri burada görünür.
      </EmptyState>
    )
  } else {
    body = (
      <>
        <Table
          columns={columns}
          rows={list.data.items}
          rowKey={(row) => row.subscription_id}
          caption="Ödeme listesi"
        />
        <Pagination
          total={list.data.total}
          page={list.data.page}
          pageSize={list.data.page_size}
          ofNoun="abonelikten"
          onPageChange={setPage}
        />
      </>
    )
  }

  const totals = summary.data
  return (
    <Page
      title="Ödemeler"
      breadcrumb={[{ label: 'Abonelikler' }, { label: 'Ödemeler' }]}
      actions={
        <>
          {list.dataUpdatedAt > 0 ? (
            <span className={styles.updated}>
              Son güncelleme: {clock.format(list.dataUpdatedAt)}
            </span>
          ) : null}
          <ExportButtons tab="odemeler" filters={{ ...filters }} disabled={backwards} />
        </>
      }
    >
      <section className={styles.stats} aria-label="Tahsilat özeti">
        <StatCard
          label="Bugün Alınan"
          icon={<ClockIcon />}
          tone="success"
          value={totals ? <Money value={totals.collected_today} /> : '—'}
        />
        <StatCard
          label="Bu Ay Alınan"
          icon={<CalendarIcon />}
          tone="success"
          value={totals ? <Money value={totals.collected_month} /> : '—'}
        />
        <StatCard
          label="Kalan Alacak"
          icon={<ClipboardIcon />}
          tone="warning"
          value={totals ? <Money value={totals.outstanding_total} /> : '—'}
        />
        <StatCard
          label="Geciken Abonelik"
          icon={<WarningIcon />}
          tone="danger"
          value={totals ? formatNumber(totals.late_count) : '—'}
        />
      </section>
      <Card>
        <Toolbar>
          <SearchInput
            key={searchKey}
            label="Ödeme ara"
            placeholder="Üye adı, telefon veya e-posta ara"
            onSearch={(q) => change({ q })}
          />
          <Select
            aria-label="Ödeme durumu"
            value={filters.state}
            onChange={(event) => change({ state: event.target.value as PaymentFilter | '' })}
          >
            <option value="">Tüm Ödemeler</option>
            {Object.entries(STATES).map(([code, label]) => (
              <option key={code} value={code}>
                {label}
              </option>
            ))}
          </Select>
          <Select
            aria-label="Plan"
            value={filters.plan_id}
            onChange={(event) => change({ plan_id: event.target.value })}
          >
            <option value="">Tüm Planlar</option>
            {(plans.data ?? []).map((plan) => (
              <option key={plan.plan_id} value={plan.plan_id}>
                {plan.name}
              </option>
            ))}
          </Select>
          <DateRange
            label="Başlangıç"
            from={filters.starts_from}
            to={filters.starts_to}
            onChange={({ date_from, date_to }) =>
              change({ starts_from: date_from, starts_to: date_to })
            }
          />
        </Toolbar>
        {body}
      </Card>
      {dialog?.kind === 'pay' ? (
        <PaymentDialog subscriptionId={dialog.id} onClose={() => setDialog(null)} />
      ) : null}
      {dialog?.kind === 'correct' ? (
        <CorrectionDialog subscriptionId={dialog.id} onClose={() => setDialog(null)} />
      ) : null}
    </Page>
  )
}
