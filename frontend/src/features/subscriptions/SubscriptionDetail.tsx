/** One subscription with its hour-credit ledger (P3-L1) and payment status (P3-L2). */
import type { ReactNode } from 'react'
import { formatDate, formatDateTime } from '../../shared/format'
import { subscriptionTypeLabel } from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Card } from '../../shared/ui/Card'
import { ErrorState, Skeleton } from '../../shared/ui/States'
import { CreditMovementTable } from './CreditMovementTable'
import { fixedSlotText, stateBadge } from './labels'
import { PaymentStatusBadge } from './PaymentStatusBadge'
import styles from './Subscriptions.module.css'
import type { RemoteData, SubscriptionDetailData } from './types'

function facts(item: SubscriptionDetailData): [string, ReactNode][] {
  const list: [string, ReactNode][] = [
    ['Üye', `${item.member_name} (${item.member_email})`],
    ['Başlangıç', formatDate(item.starts_on)],
    ['Bitiş', formatDate(item.ends_on)],
    ['Ek süre sonu', `${formatDate(item.grace_ends_on)} (${item.grace_days} gün)`],
  ]
  if (item.package_hours !== null) {
    list.push(['Kalan saat hakkı', `${item.remaining_hours ?? 0} / ${item.package_hours} saat`])
  }
  if (item.fixed_weekday !== null && item.fixed_start_time !== null) {
    list.push(['Sabit saat', fixedSlotText(item.fixed_weekday, item.fixed_start_time)])
  }
  list.push(
    ['Telafi hakkı (hesapta)', `${item.member_makeup_hours} saat`],
    ['Ödeme', <PaymentStatusBadge key="payment" status={item.payment_status} />],
  )
  if (item.paid_at !== null) {
    list.push([
      'Ödemeyi kaydeden',
      `${item.paid_marked_by_name ?? '—'}, ${formatDateTime(item.paid_at)}`,
    ])
  }
  list.push(['Tanımlayan', `${item.created_by_name}, ${formatDateTime(item.created_at)}`])
  return list
}

export function SubscriptionDetail({ detail }: { detail: RemoteData<SubscriptionDetailData> }) {
  if (detail.state === 'pending') {
    return (
      <Card>
        <Skeleton lines={6} label="Abonelik yükleniyor" />
      </Card>
    )
  }
  if (detail.state === 'error') {
    return (
      <Card>
        <ErrorState title="Abonelik yüklenemedi" onRetry={detail.onRetry}>
          {detail.message}
        </ErrorState>
      </Card>
    )
  }
  const item = detail.data
  const state = stateBadge(item)
  return (
    <div className={styles.detail}>
      <Card
        title={`${subscriptionTypeLabel[item.subscription_type]} Abonelik`}
        action={<Badge tone={state.tone}>{state.label}</Badge>}
        padded
      >
        <dl className={styles.facts}>
          {facts(item).map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </Card>
      <Card title="Saat hareketleri">
        <CreditMovementTable rows={item.movements} />
      </Card>
    </div>
  )
}
