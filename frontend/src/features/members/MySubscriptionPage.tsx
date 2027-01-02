/** Aboneliğim — /aboneligim (P3-K2). */
import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { ApiError } from '../../shared/api/client'
import { formatDate, formatDateTime } from '../../shared/format'
import { paymentMethodLabel } from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Card } from '../../shared/ui/Card'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Money } from '../../shared/ui/Money'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import { HistoryTimeline } from '../subscriptions/HistoryTimeline'
import { planTitle } from '../subscriptions/labels'
import { priceNote } from '../subscriptions/money'
import { PaymentStateBadge } from '../subscriptions/PaymentStateBadge'
import { RenewalRequestAction } from '../subscriptions/RenewalRequestAction'
import styles from './MemberPanel.module.css'
import { myApi, myKeys, type MySubscription } from './my-api'

/** The renewal notice goes out this many days before the end (KAPSAM, decision 7). */
const RENEWAL_NOTICE_DAYS = 5
const WEEKDAYS = ['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi', 'Pazar']

function RenewalInfo({ item }: { item: MySubscription }) {
  if (item.renewal_requested) {
    return (
      <InlineAlert tone="info" title="Yeni döneminiz hazırlandı">
        <p>Yeni dönem, ödemeniz işlendiğinde “Ödendi” olarak görünür.</p>
      </InlineAlert>
    )
  }
  if (!item.has_started || item.days_left > RENEWAL_NOTICE_DAYS) return null
  const grace = formatDate(item.grace_ends_on)
  const renew = (
    <RenewalRequestAction
      subscriptionId={item.subscription_id}
      name={planTitle(item)}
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

/** "12 gün"; after the end the days of the grace period. */
function daysLeft(item: MySubscription): string {
  if (item.days_left > 0) return `${item.days_left} gün`
  if (item.days_left === 0) return 'Bugün bitiyor'
  const end = (Date.parse(item.grace_ends_on) - Date.parse(item.ends_on)) / 86_400_000
  return `Ek süre: ${end + item.days_left} gün kaldı`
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
  if (item.has_started) facts.push(['Kalan süre', daysLeft(item)])
  if (item.price !== null) {
    const note = priceNote(item)
    facts.push(
      [
        note ? 'İndirimli fiyat' : 'Fiyat',
        <span key="price">
          <Money value={item.price} />
          {note ? <small className={styles.small}>{note}</small> : null}
        </span>,
      ],
      ['Ödenen', <Money key="paid" value={item.paid_total} />],
      ['Kalan tutar', <Money key="left" value={item.remaining_amount ?? '0'} />],
    )
  }
  if (!item.renewal_requested && item.next_period.price !== null) {
    facts.push(['Yenileme fiyatı', <Money key="next" value={item.next_period.price} />])
  }
  return (
    <Card
      title={planTitle(item)}
      action={
        <span className={styles.badges}>
          {item.has_started ? null : <Badge tone="info">Sonraki dönem</Badge>}
          <PaymentStateBadge state={item.payment_state} />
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
      {item.payments.length > 0 ? (
        <section className={styles.payments}>
          <h3>Ödemelerim</h3>
          <ul className={styles.rows}>
            {item.payments.map((row, index) => (
              <li key={`${row.paid_at}-${index}`} className={styles.row}>
                <div className={styles.rowText}>
                  <strong>
                    {Number(row.amount) < 0 ? 'Düzeltme' : paymentMethodLabel[row.method]}
                  </strong>
                  <span>
                    {formatDateTime(row.paid_at)} · {planTitle(item)}, {formatDate(item.starts_on)}{' '}
                    – {formatDate(item.ends_on)}
                  </span>
                </div>
                <strong>
                  <Money value={row.amount} />
                </strong>
              </li>
            ))}
          </ul>
        </section>
      ) : null}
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
        <Card title="Geçmişim">
          <HistoryTimeline scope="me" />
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
