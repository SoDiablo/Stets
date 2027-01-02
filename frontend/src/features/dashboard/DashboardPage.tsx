/**
 * Genel Bakış — screen 9.2, route / (FR-38). Owner: Kusai (SoDiablo). K1 / M2-KUS-05.
 *
 * "Hızlı İşlemler", six counts (D-15), the Proje 3 counts of the user's role (P3-K5) and the open
 * alerts for the role (D-19). Every card opens the page that lists what it counts, and a role
 * sees only the cards it can open (#192). A count whose module is not ready yet shows "—" and
 * "Veri hazırlanıyor" instead of a made-up number.
 * The charts of 9.2 are postponed (MVP).
 */
import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { ApiError } from '../../shared/api/client'
import { formatDateTime, formatMoney, formatNumber } from '../../shared/format'
import { usePermission } from '../../shared/hooks/useAuth'
import { alertTypeLabel, alertTypeTone } from '../../shared/labels/tr'
import type { PageKey } from '../../shared/permissions'
import { Card, StatCard } from '../../shared/ui/Card'
import {
  BoxIcon,
  CalendarIcon,
  ChartIcon,
  ClipboardIcon,
  ClockIcon,
  PackageIcon,
  UserCheckIcon,
  UsersIcon,
  WarningIcon,
  WrenchIcon,
} from '../../shared/ui/icons'
import { Money } from '../../shared/ui/Money'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import type { Tone } from '../../shared/ui/tone'
import { notificationTarget } from '../notifications/target'
import { useOpenRecord } from '../notifications/use-open-record'
import { paymentKeys, paymentsApi, type PaymentSummary } from '../subscriptions/payment-api'
import { dashboardApi, dashboardKeys, type DashboardSummary, type RecentAlert } from './api'
import styles from './DashboardPage.module.css'
import { QuickActions } from './QuickActions'
import { timeAgo } from './relative-time'

const REFRESH_MS = 60_000
const PENDING = 'Veri hazırlanıyor'

/** The counts and, for the reception, the totals of the Ödemeler page. */
type Counts = DashboardSummary & { payments?: PaymentSummary }

interface Indicator {
  key: string
  label: string
  icon: ReactNode
  tone: Tone
  /** `null` = not ready yet, `undefined` = not for this role (no card). */
  value: (s: Counts) => number | null | undefined
  subtitle: (s: Counts) => string
  /** The page that lists what is counted; no card for a role that cannot open it. */
  page: PageKey
  to: string
  /** The value is an amount in TL. */
  money?: boolean
}

// Order and wording as wireframe 9.2 with the six FR-38 indicators (D-15).
const INDICATORS: readonly Indicator[] = [
  {
    key: 'products',
    page: 'stok',
    to: '/stok',
    label: 'Toplam Ürün',
    icon: <PackageIcon />,
    tone: 'info',
    value: (s) => s.total_products,
    subtitle: (s) =>
      s.total_quantity === null
        ? 'aktif ürün'
        : `${formatNumber(s.total_quantity)} adet toplam miktar`,
  },
  {
    key: 'low-stock',
    page: 'stok',
    to: '/stok?durum=AZALAN',
    label: 'Düşük Stok',
    icon: <WarningIcon />,
    tone: 'warning',
    value: (s) => s.low_stock_products,
    subtitle: () => 'ürün minimumda veya altında',
  },
  {
    key: 'assignments',
    page: 'zimmet',
    to: '/zimmet?sekme=zimmetler#aktif-zimmetler',
    label: 'Aktif Zimmet',
    icon: <UserCheckIcon />,
    tone: 'success',
    value: (s) => s.active_assignments,
    subtitle: () => 'kişide bulunan ekipman',
  },
  {
    key: 'overdue',
    page: 'zimmet',
    to: '/zimmet?sekme=zimmetler&gecikmis=1#aktif-zimmetler',
    label: 'Gecikmiş İade',
    icon: <ClockIcon />,
    tone: 'danger',
    value: (s) => s.overdue_assignments,
    subtitle: () => 'iade tarihi geçti',
  },
  {
    key: 'faults',
    page: 'arizalar',
    to: '/arizalar?durum=ACIKLAR',
    label: 'Açık Arıza',
    icon: <WrenchIcon />,
    tone: 'danger',
    value: (s) => s.open_faults,
    subtitle: () => 'çözülmeyi bekliyor',
  },
  {
    key: 'maintenance',
    page: 'bakim',
    to: '/bakim?durum=YAKLASAN',
    label: 'Yaklaşan Bakım',
    icon: <CalendarIcon />,
    tone: 'info',
    value: (s) => s.upcoming_maintenance,
    subtitle: (s) =>
      s.overdue_maintenance ? `3 gün içinde · ${s.overdue_maintenance} gecikmiş` : '3 gün içinde',
  },
  // Proje 3 (P3-K5)
  {
    key: 'todays-reservations',
    page: 'randevular',
    to: '/randevular?durum=GECERLI',
    label: 'Bugünkü Randevular',
    icon: <CalendarIcon />,
    tone: 'info',
    value: (s) => s.role_counts.todays_reservations,
    subtitle: () => 'iptal ve ertelenenler hariç',
  },
  {
    key: 'inside',
    page: 'uyeler',
    to: '/uyeler?iceride=1',
    label: 'Şu An İçeride',
    icon: <UsersIcon />,
    tone: 'success',
    value: (s) => s.role_counts.inside_now,
    subtitle: () => 'giriş yapmış, çıkmamış üye',
  },
  {
    key: 'payment-pending',
    page: 'odemeler',
    to: '/odemeler?durum=ODENMEDI',
    label: 'Ödeme Bekleyen Abonelikler',
    icon: <ClipboardIcon />,
    tone: 'warning',
    value: (s) => s.role_counts.payment_pending,
    subtitle: () => 'ek süredekiler dahil',
  },
  {
    key: 'collected-today',
    page: 'odemeler',
    to: '/odemeler',
    label: 'Bugün Alınan',
    icon: <ChartIcon />,
    tone: 'success',
    value: (s) => (s.payments ? Number(s.payments.collected_today) : null),
    subtitle: () => 'bugün kaydedilen ödemeler',
    money: true,
  },
  {
    key: 'late-payments',
    page: 'odemeler',
    to: '/odemeler?durum=GECIKTI',
    label: 'Geciken Ödeme',
    icon: <WarningIcon />,
    tone: 'danger',
    value: (s) => s.payments?.late_count ?? null,
    subtitle: () => 'ödeme süresi geçen abonelik',
  },
  {
    key: 'postponed',
    page: 'randevular',
    to: '/randevular?durum=ERTELENDI&sonrasi=1',
    label: 'Ertelenen Randevular',
    icon: <ClockIcon />,
    tone: 'warning',
    value: (s) => s.role_counts.postponed_reservations,
    subtitle: () => 'bugün ve sonrası için',
  },
  {
    key: 'equipment-requests',
    page: 'ekipmanTalepleri',
    to: '/ekipman-talepleri',
    label: 'Bekleyen Ekipman Talepleri',
    icon: <BoxIcon />,
    tone: 'warning',
    value: (s) => s.role_counts.pending_equipment_requests,
    subtitle: () => 'Depo kararını bekliyor',
  },
]

export function DashboardPage() {
  const { canOpenPage } = usePermission()
  const payments = useQuery({
    queryKey: paymentKeys.summary,
    queryFn: ({ signal }) => paymentsApi.summary(signal),
    refetchInterval: REFRESH_MS,
    enabled: canOpenPage('odemeler'),
  })
  const summary = useQuery({
    queryKey: dashboardKeys.summary,
    queryFn: ({ signal }) => dashboardApi.summary(signal),
    refetchInterval: REFRESH_MS,
  })

  let body: ReactNode
  if (summary.isPending) {
    body = <Skeleton lines={6} label="Göstergeler yükleniyor" />
  } else if (summary.isError) {
    body = (
      <ErrorState title="Göstergeler yüklenemedi" onRetry={() => void summary.refetch()}>
        {summary.error instanceof ApiError ? summary.error.message : undefined}
      </ErrorState>
    )
  } else {
    const data: Counts = { ...summary.data, payments: payments.data }
    body = (
      <>
        <section className={styles.stats} aria-label="Göstergeler">
          {INDICATORS.map((indicator) => {
            const value = indicator.value(data)
            if (value === undefined || !canOpenPage(indicator.page)) return null
            const text = indicator.money ? formatMoney : formatNumber
            return (
              <StatCard
                key={indicator.key}
                label={indicator.label}
                icon={indicator.icon}
                tone={indicator.tone}
                to={indicator.to}
                linkLabel={`${indicator.label}: ${value === null ? PENDING : text(value)}`}
                value={
                  value === null ? (
                    <span aria-label={PENDING}>—</span>
                  ) : indicator.money ? (
                    <Money value={value} />
                  ) : (
                    formatNumber(value)
                  )
                }
                subtitle={value === null ? PENDING : indicator.subtitle(data)}
              />
            )
          })}
        </section>
        <RecentAlerts alerts={data.recent_alerts} />
      </>
    )
  }

  return (
    <Page
      title="Genel Bakış"
      actions={
        summary.isSuccess ? (
          <span className={styles.updated}>
            Son güncelleme: {formatDateTime(new Date(summary.dataUpdatedAt).toISOString())}
          </span>
        ) : undefined
      }
    >
      <QuickActions equipmentRequests={summary.data?.role_counts.pending_equipment_requests} />
      {body}
    </Page>
  )
}

function RecentAlerts({ alerts }: { alerts: readonly RecentAlert[] }) {
  const { canOpenPage } = usePermission()
  const { open } = useOpenRecord()
  return (
    <Card title="Son Bildirimler" className={styles.alerts}>
      {alerts.length === 0 ? (
        <EmptyState level={3} title="Açık bildirim yok">
          Rolünüzü ilgilendiren yeni bir uyarı olduğunda burada görünür.
        </EmptyState>
      ) : (
        <ul className={styles.list}>
          {alerts.map((alert) => {
            const item = { ...alert, source: 'alert' as const, id: alert.alert_id, title: null }
            const target = notificationTarget(item, canOpenPage)
            const text = (
              <>
                <b>{alertTypeLabel[alert.alert_type]}</b>
                <span>{alert.message}</span>
              </>
            )
            return (
              <li key={alert.alert_id} className={styles.item}>
                <span className={`${styles.mark} ${styles[alertTypeTone[alert.alert_type]]}`} />
                {target ? (
                  <button
                    type="button"
                    className={`${styles.text} ${styles.open}`}
                    onClick={() => void open(item, target)}
                  >
                    {text}
                  </button>
                ) : (
                  <div className={styles.text}>{text}</div>
                )}
                <time dateTime={alert.created_at} title={formatDateTime(alert.created_at)}>
                  {timeAgo(alert.created_at)}
                </time>
              </li>
            )
          })}
        </ul>
      )}
    </Card>
  )
}
