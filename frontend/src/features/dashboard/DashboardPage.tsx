/**
 * Genel Bakış — screen 9.2, route / (FR-38). Owner: Kusai (SoDiablo). K1 / M2-KUS-05.
 *
 * Six counts (D-15), the Proje 3 counts of the user's role (P3-K5) and the open alerts for the user's role (D-19). A count whose module is not
 * ready yet shows "—" and "Veri hazırlanıyor" instead of a made-up number.
 * The charts of 9.2 are postponed (MVP).
 */
import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { ApiError } from '../../shared/api/client'
import { formatDateTime, formatNumber } from '../../shared/format'
import { alertTypeLabel, alertTypeTone } from '../../shared/labels/tr'
import { Card, StatCard } from '../../shared/ui/Card'
import {
  BoxIcon,
  CalendarIcon,
  ClipboardIcon,
  ClockIcon,
  PackageIcon,
  UserCheckIcon,
  UsersIcon,
  WarningIcon,
  WrenchIcon,
} from '../../shared/ui/icons'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import type { Tone } from '../../shared/ui/tone'
import { dashboardApi, dashboardKeys, type DashboardSummary, type RecentAlert } from './api'
import styles from './DashboardPage.module.css'
import { timeAgo } from './relative-time'

const REFRESH_MS = 60_000
const PENDING = 'Veri hazırlanıyor'

interface Indicator {
  key: string
  label: string
  icon: ReactNode
  tone: Tone
  /** `null` = not ready yet, `undefined` = not for this role (no card). */
  value: (s: DashboardSummary) => number | null | undefined
  subtitle: (s: DashboardSummary) => string
  /** The page that lists what is counted. */
  to?: string
}

// Order and wording as wireframe 9.2 with the six FR-38 indicators (D-15).
const INDICATORS: readonly Indicator[] = [
  {
    key: 'products',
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
    label: 'Düşük Stok',
    icon: <WarningIcon />,
    tone: 'warning',
    value: (s) => s.low_stock_products,
    subtitle: () => 'ürün minimumda veya altında',
  },
  {
    key: 'assignments',
    label: 'Aktif Zimmet',
    icon: <UserCheckIcon />,
    tone: 'success',
    value: (s) => s.active_assignments,
    subtitle: () => 'kişide bulunan ekipman',
  },
  {
    key: 'overdue',
    label: 'Gecikmiş İade',
    icon: <ClockIcon />,
    tone: 'danger',
    value: (s) => s.overdue_assignments,
    subtitle: () => 'iade tarihi geçti',
  },
  {
    key: 'faults',
    label: 'Açık Arıza',
    icon: <WrenchIcon />,
    tone: 'danger',
    value: (s) => s.open_faults,
    subtitle: () => 'çözülmeyi bekliyor',
  },
  {
    key: 'maintenance',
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
    label: 'Bugünkü Randevular',
    icon: <CalendarIcon />,
    tone: 'info',
    value: (s) => s.role_counts.todays_reservations,
    subtitle: () => 'iptal ve ertelenenler hariç',
  },
  {
    key: 'inside',
    label: 'Şu An İçeride',
    icon: <UsersIcon />,
    tone: 'success',
    value: (s) => s.role_counts.inside_now,
    subtitle: () => 'giriş yapmış, çıkmamış üye',
  },
  {
    key: 'payment-pending',
    label: 'Ödeme Bekleyen Abonelikler',
    icon: <ClipboardIcon />,
    tone: 'warning',
    value: (s) => s.role_counts.payment_pending,
    subtitle: () => 'ek süredekiler dahil',
    to: '/odemeler?durum=ODENMEDI',
  },
  {
    key: 'postponed',
    label: 'Ertelenen Randevular',
    icon: <ClockIcon />,
    tone: 'warning',
    value: (s) => s.role_counts.postponed_reservations,
    subtitle: () => 'bugün ve sonrası için',
  },
  {
    key: 'equipment-requests',
    label: 'Bekleyen Ekipman Talepleri',
    icon: <BoxIcon />,
    tone: 'warning',
    value: (s) => s.role_counts.pending_equipment_requests,
    subtitle: () => 'Depo kararını bekliyor',
  },
]

export function DashboardPage() {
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
    const data = summary.data
    body = (
      <>
        <section className={styles.stats} aria-label="Göstergeler">
          {INDICATORS.map((indicator) => {
            const value = indicator.value(data)
            if (value === undefined) return null
            return (
              <StatCard
                key={indicator.key}
                label={indicator.label}
                icon={indicator.icon}
                tone={indicator.tone}
                to={indicator.to}
                value={value === null ? <span aria-label={PENDING}>—</span> : formatNumber(value)}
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
      {body}
    </Page>
  )
}

function RecentAlerts({ alerts }: { alerts: readonly RecentAlert[] }) {
  return (
    <Card title="Son Bildirimler" className={styles.alerts}>
      {alerts.length === 0 ? (
        <EmptyState level={3} title="Açık bildirim yok">
          Rolünüzü ilgilendiren yeni bir uyarı olduğunda burada görünür.
        </EmptyState>
      ) : (
        <ul className={styles.list}>
          {alerts.map((alert) => (
            <li key={alert.alert_id} className={styles.item}>
              <span className={`${styles.mark} ${styles[alertTypeTone[alert.alert_type]]}`} />
              <div className={styles.text}>
                <b>{alertTypeLabel[alert.alert_type]}</b>
                <span>{alert.message}</span>
              </div>
              <time dateTime={alert.created_at} title={formatDateTime(alert.created_at)}>
                {timeAgo(alert.created_at)}
              </time>
            </li>
          ))}
        </ul>
      )}
    </Card>
  )
}
