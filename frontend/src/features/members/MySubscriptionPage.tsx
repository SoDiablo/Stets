/** Aboneliğim — /aboneligim (P3-K2). */
import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { ApiError } from '../../shared/api/client'
import { formatDate } from '../../shared/format'
import {
  paymentStatusLabel,
  paymentStatusTone,
  subscriptionTypeLabel,
} from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Card } from '../../shared/ui/Card'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import { RenewalRequestAction } from '../subscriptions/RenewalRequestAction'
import styles from './MemberPanel.module.css'
import { myApi, myKeys, type MySubscription } from './my-api'

/** The renewal notice goes out this many days before the end (KAPSAM, decision 7). */
const RENEWAL_NOTICE_DAYS = 5
const WEEKDAYS = ['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi', 'Pazar']

function RenewalInfo({ item }: { item: MySubscription }) {
  if (item.renewal_requested) {
    return (
      <InlineAlert tone="info" title="Yenileme talebiniz alındı">
        <p>Yeni dönem, ödemeniz işlendiğinde “Ödendi” olarak görünür.</p>
      </InlineAlert>
    )
  }
  if (!item.has_started || item.days_left > RENEWAL_NOTICE_DAYS) return null
  const grace = formatDate(item.grace_ends_on)
  const renew = (
    <RenewalRequestAction
      subscriptionId={item.subscription_id}
      name={`${subscriptionTypeLabel[item.subscription_type]} abonelik`}
      nextPeriod={item.next_period}
      requested={item.renewal_requested}
    />
  )
  return item.days_left < 0 ? (
    <InlineAlert tone="warning" title="Aboneliğinizin süresi bitti">
      <p>{grace} tarihine kadar yenilenmezse kapanır ve yeniden kayıt gerekir.</p>
      {renew}
    </InlineAlert>
  ) : (
    <InlineAlert
      tone="warning"
      title={
        item.days_left === 0
          ? 'Aboneliğiniz bugün bitiyor'
          : `Aboneliğinizin bitmesine ${item.days_left} gün kaldı`
      }
    >
      <p>Yenilemek için son gün: {grace}.</p>
      {renew}
    </InlineAlert>
  )
}

function Subscription({ item }: { item: MySubscription }) {
  const facts: [string, ReactNode][] = []
  if (item.facility_name) facts.push(['Alan', item.facility_name])
  if (item.fixed_weekday !== null && item.fixed_start_time !== null) {
    facts.push([
      'Sabit saat',
      `Her ${WEEKDAYS[item.fixed_weekday]} ${item.fixed_start_time.slice(0, 5)}`,
    ])
  }
  if (item.remaining_hours !== null) {
    facts.push([
      'Kalan saat hakkı',
      item.package_hours === null
        ? `${item.remaining_hours} saat`
        : `${item.remaining_hours} / ${item.package_hours} saat`,
    ])
  }
  facts.push(['Başlangıç', formatDate(item.starts_on)], ['Bitiş', formatDate(item.ends_on)])
  return (
    <Card
      title={`${subscriptionTypeLabel[item.subscription_type]} Abonelik`}
      action={
        <span className={styles.badges}>
          {item.has_started ? null : <Badge tone="info">Sonraki dönem</Badge>}
          <Badge tone={paymentStatusTone[item.payment_status]}>
            {paymentStatusLabel[item.payment_status]}
          </Badge>
        </span>
      }
      padded
    >
      {item.has_started ? null : (
        <p className={styles.ahead}>{formatDate(item.starts_on)} tarihinde başlar.</p>
      )}
      <dl className={styles.facts}>
        {facts.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{value}</dd>
          </div>
        ))}
      </dl>
      <RenewalInfo item={item} />
    </Card>
  )
}

export function MySubscriptionPage() {
  const query = useQuery({
    queryKey: myKeys.subscriptions,
    queryFn: ({ signal }) => myApi.subscriptions(signal),
  })

  let body
  if (query.data) {
    const { subscriptions, makeup_hours } = query.data
    body = (
      <>
        {subscriptions.length > 0 ? (
          subscriptions.map((item) => <Subscription key={item.subscription_id} item={item} />)
        ) : (
          <Card>
            <EmptyState title="Aktif aboneliğiniz yok">
              Aboneliğinizi tesis görevlisi tanımlar. Abonelik türleri ve ödeme için tesise
              başvurun.
            </EmptyState>
          </Card>
        )}
        <Card title="Telafi hakkı" padded>
          <p className={styles.makeup}>
            <strong>{makeup_hours} saat</strong>{' '}
            {makeup_hours > 0
              ? 'Yeni randevunuzda önce telafi hakkınız kullanılır.'
              : 'Tesis kaynaklı ertelenen randevular için burada telafi hakkı görünür.'}
          </p>
        </Card>
      </>
    )
  } else if (query.isError) {
    body = (
      <Card>
        <ErrorState title="Abonelik bilgisi yüklenemedi" onRetry={() => void query.refetch()}>
          {query.error instanceof ApiError ? query.error.message : undefined}
        </ErrorState>
      </Card>
    )
  } else {
    body = (
      <Card>
        <Skeleton lines={5} label="Abonelik yükleniyor" />
      </Card>
    )
  }

  return (
    <Page title="Aboneliğim" breadcrumb={[{ label: 'Aboneliğim' }]}>
      {body}
    </Page>
  )
}
