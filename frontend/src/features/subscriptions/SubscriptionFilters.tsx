/** Search and filters above the subscription table; filters apply at once. */
import {
  paymentStatusLabel,
  subscriptionTypeLabel,
  type PaymentStatus,
  type SubscriptionType,
} from '../../shared/labels/tr'
import { Select } from '../../shared/ui/Field'
import { SearchInput, Toolbar } from '../../shared/ui/Toolbar'
import { subscriptionStatusLabel } from './labels'
import type { SubscriptionFilters as Filters, SubscriptionStatus } from './types'

const TYPES: readonly SubscriptionType[] = ['SINIRSIZ', 'PAKET', 'SABIT_SAAT']
const STATUSES: readonly SubscriptionStatus[] = ['AKTIF', 'KAPANDI']
const PAYMENTS: readonly PaymentStatus[] = ['ODEME_BEKLENIYOR', 'ODENDI']

export interface SubscriptionFiltersProps {
  value: Filters
  onChange: (next: Filters) => void
  /** Change it to clear the search box from outside ("Filtreleri Temizle"). */
  searchKey?: number
}

export function SubscriptionFilters({ value, onChange, searchKey }: SubscriptionFiltersProps) {
  return (
    <Toolbar>
      <SearchInput
        key={searchKey}
        defaultValue={value.q}
        label="Üye ara"
        placeholder="Üye adı veya e-posta ara"
        onSearch={(q) => onChange({ ...value, q })}
      />
      <Select
        aria-label="Abonelik türü"
        value={value.type}
        onChange={(event) => onChange({ ...value, type: event.target.value as Filters['type'] })}
      >
        <option value="">Tüm Türler</option>
        {TYPES.map((type) => (
          <option key={type} value={type}>
            {subscriptionTypeLabel[type]}
          </option>
        ))}
      </Select>
      <Select
        aria-label="Abonelik durumu"
        value={value.status}
        onChange={(event) =>
          onChange({ ...value, status: event.target.value as Filters['status'] })
        }
      >
        <option value="">Tüm Durumlar</option>
        {STATUSES.map((status) => (
          <option key={status} value={status}>
            {subscriptionStatusLabel[status]}
          </option>
        ))}
      </Select>
      <Select
        aria-label="Ödeme durumu"
        value={value.payment}
        onChange={(event) =>
          onChange({ ...value, payment: event.target.value as Filters['payment'] })
        }
      >
        <option value="">Tüm Ödemeler</option>
        {PAYMENTS.map((payment) => (
          <option key={payment} value={payment}>
            {paymentStatusLabel[payment]}
          </option>
        ))}
      </Select>
    </Toolbar>
  )
}
