/** One subscription: facts, price and payments, notes, hour ledger (P3-L1, P3-L2) and history
 * (#175). `onCorrect` only for Yönetici. */
import type { ReactNode } from 'react'
import { formatDate, formatDateTime, formatMoney } from '../../shared/format'
import { paymentMethodLabel, subscriptionTypeLabel } from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Money } from '../../shared/ui/Money'
import { ErrorState, Skeleton } from '../../shared/ui/States'
import { CreditMovementTable } from './CreditMovementTable'
import { HistoryTimeline } from './HistoryTimeline'
import { fixedSlotText, planTitle, stateBadge } from './labels'
import { priceNote } from './money'
import { NotesCard } from './NotesCard'
import { PaymentStateBadge } from './PaymentStateBadge'
import { canRenew, renewalOpensOn } from './renewal-api'
import styles from './Subscriptions.module.css'
import type { RemoteData, SubscriptionDetailData } from './types'

function facts(item: SubscriptionDetailData): [string, ReactNode][] {
  const list: [string, ReactNode][] = [
    ['Üye', `${item.member_name} (${item.member_email})`],
    ['Tür', subscriptionTypeLabel[item.subscription_type]],
    ['Başlangıç', formatDate(item.starts_on)],
    ['Bitiş', formatDate(item.ends_on)],
    ['Ek süre sonu', `${formatDate(item.grace_ends_on)} (${item.grace_days} gün)`],
  ]
  if (item.status === 'AKTIF' && !item.renewal_requested && !canRenew(item)) {
    list.push(['Yenileme açılışı', formatDate(renewalOpensOn(item))])
  }
  if (item.package_hours !== null) {
    list.push(['Kalan saat hakkı', `${item.remaining_hours ?? 0} / ${item.package_hours} saat`])
  }
  if (item.fixed_weekday !== null && item.fixed_start_time !== null) {
    list.push(['Sabit saat', fixedSlotText(item.fixed_weekday, item.fixed_start_time)])
  }
  list.push(['Telafi hakkı (hesapta)', `${item.member_makeup_hours} saat`])
  if (item.price === null && item.paid_at !== null) {
    list.push([
      'Ödemeyi kaydeden',
      `${item.paid_marked_by_name ?? '—'}, ${formatDateTime(item.paid_at)}`,
    ])
  }
  list.push(['Tanımlayan', `${item.created_by_name}, ${formatDateTime(item.created_at)}`])
  return list
}

function money(item: SubscriptionDetailData): [string, ReactNode][] {
  const list: [string, ReactNode][] = [
    ['Durum', <PaymentStateBadge key="state" state={item.payment_state} />],
  ]
  if (item.price === null) return [...list, ['Fiyat', 'Girilmedi']]
  const note = priceNote(item)
  list.push(
    [
      note ? 'İndirimli fiyat' : 'Fiyat',
      <span key="price">
        <Money value={item.price} />
        {note ? <span className={styles.note}>{note}</span> : null}
      </span>,
    ],
    ['Ödenen', <Money key="paid" value={item.paid_total} />],
    ['Kalan', <Money key="left" value={item.remaining_amount ?? '0'} />],
  )
  if (item.status === 'AKTIF' && !item.renewal_requested && item.next_period.price !== null) {
    list.push(['Yenileme fiyatı', <Money key="next" value={item.next_period.price} />])
  }
  return list
}

function Facts({ list }: { list: [string, ReactNode][] }) {
  return (
    <dl className={styles.facts}>
      {list.map(([label, value]) => (
        <div key={label}>
          <dt>{label}</dt>
          <dd>{value}</dd>
        </div>
      ))}
    </dl>
  )
}

function PaymentRows({
  item,
  onCorrect,
}: {
  item: SubscriptionDetailData
  onCorrect?: (paymentId: number) => void
}) {
  if (item.payments.length === 0) return <p className={styles.empty}>Henüz ödeme kaydı yok.</p>
  return (
    <ul className={styles.rows} aria-label="Ödemeler">
      {item.payments.map((row) => (
        <li key={row.payment_id}>
          <span>
            <strong>
              {row.correction_of === null ? paymentMethodLabel[row.method] : 'Düzeltme'}
              {row.note ? `: ${row.note}` : ''}
            </strong>
            <span className={styles.muted}>
              {formatDateTime(row.correction_of === null ? row.paid_at : row.created_at)} ·{' '}
              {row.recorded_by_name}
            </span>
          </span>
          <span className={`${styles.amount} ${row.correction_of === null ? '' : styles.negative}`}>
            <Money value={row.amount} />
          </span>
          {onCorrect && Number(row.net_amount) > 0 ? (
            <Button
              variant="ghost"
              aria-label={`${formatMoney(row.amount)} ödemesini düzelt`}
              onClick={() => onCorrect(row.payment_id)}
            >
              Düzelt
            </Button>
          ) : null}
        </li>
      ))}
    </ul>
  )
}

export interface SubscriptionDetailProps {
  detail: RemoteData<SubscriptionDetailData>
  onCorrect?: (paymentId: number) => void
}

export function SubscriptionDetail({ detail, onCorrect }: SubscriptionDetailProps) {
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
      <Card title={planTitle(item)} action={<Badge tone={state.tone}>{state.label}</Badge>} padded>
        <Facts list={facts(item)} />
      </Card>
      <Card title="Ödeme">
        <div className={styles.noteForm}>
          <Facts list={money(item)} />
        </div>
        <PaymentRows item={item} onCorrect={onCorrect} />
      </Card>
      <NotesCard subscriptionId={item.subscription_id} notes={item.notes} />
      <Card title="Saat hareketleri">
        <CreditMovementTable rows={item.movements} />
      </Card>
      <Card title="Geçmiş">
        <HistoryTimeline scope={{ subscription_id: item.subscription_id }} />
      </Card>
    </div>
  )
}
