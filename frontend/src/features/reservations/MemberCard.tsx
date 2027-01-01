/** The chosen member in the staff booking form: phone, subscriptions, and what blocks a booking. */
import { formatDate } from '../../shared/format'
import { subscriptionTypeLabel } from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { RecordCard } from '../../shared/ui/RecordCard'
import type { MemberBookingInfo } from './api'

export interface MemberCardProps {
  name: string
  /** Undefined while it loads, or when it could not be loaded. */
  info: MemberBookingInfo | undefined
  onEdit?: () => void
}

export function MemberCard({ name, info, onEdit }: MemberCardProps) {
  const subscriptions = info?.subscriptions ?? []
  const packages = subscriptions.filter((item) => item.remaining_hours !== null)
  const hours = packages.reduce((sum, item) => sum + (item.remaining_hours ?? 0), 0)
  return (
    <RecordCard
      label="Seçilen üye"
      title={info?.full_name ?? name}
      badges={info && !info.is_active ? <Badge tone="neutral">Pasif</Badge> : null}
      details={[
        { label: 'Telefon', value: info?.phone ?? '—' },
        {
          label: 'Abonelik',
          value:
            subscriptions
              .map(
                (item) =>
                  `${subscriptionTypeLabel[item.subscription_type]} (${formatDate(item.ends_on)})`,
              )
              .join(', ') || '—',
        },
        { label: 'Kalan paket saati', value: packages.length > 0 ? hours : '—' },
        { label: 'Telafi saati', value: info?.makeup_hours || '—' },
      ]}
      onEdit={onEdit}
      editLabel="Üye bilgilerini düzenle"
    >
      {info && !info.phone ? (
        <InlineAlert tone="warning">
          Telefon numarası kayıtlı değil, randevu yapılamaz. Numarayı Depo Sorumlusu, Zimmet / İade
          ekranındaki kişi kaydına ekler.
        </InlineAlert>
      ) : null}
      {info?.has_overdue_assignment && info.has_open_assignment_exception ? (
        <InlineAlert tone="info">
          Gecikmiş zimmeti var, istisna tanındı: tek bir randevu yapılabilir.
        </InlineAlert>
      ) : null}
      {info?.has_overdue_assignment && !info.has_open_assignment_exception ? (
        <InlineAlert tone="danger" rule="BR-09">
          Bu üyenin gecikmiş zimmeti var. Yeni randevu için Yönetici istisnası gerekir.
        </InlineAlert>
      ) : null}
    </RecordCard>
  )
}
