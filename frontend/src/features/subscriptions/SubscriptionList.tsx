/** The subscription table of "Abonelikler" (P3-L1). */
import { formatDate } from '../../shared/format'
import {
  paymentStatusLabel,
  paymentStatusTone,
  subscriptionTypeLabel,
} from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Button } from '../../shared/ui/Button'
import { CellText, Table, type Column } from '../../shared/ui/Table'
import { fixedSlotText, stateBadge } from './labels'
import type { SubscriptionListItem } from './types'

function scope(item: SubscriptionListItem): string {
  if (item.subscription_type === 'PAKET' && item.package_hours !== null) {
    return `${item.remaining_hours ?? 0} / ${item.package_hours} saat kaldı`
  }
  if (
    item.subscription_type === 'SABIT_SAAT' &&
    item.fixed_weekday !== null &&
    item.fixed_start_time !== null
  ) {
    return fixedSlotText(item.fixed_weekday, item.fixed_start_time)
  }
  return 'Açık alanlara sınırsız giriş'
}

export interface SubscriptionListProps {
  items: readonly SubscriptionListItem[]
  onOpen: (item: SubscriptionListItem) => void
}

export function SubscriptionList({ items, onOpen }: SubscriptionListProps) {
  const columns: Column<SubscriptionListItem>[] = [
    {
      key: 'member',
      header: 'Üye',
      render: (item) => <CellText main={item.member_name} sub={item.member_email} />,
    },
    {
      key: 'type',
      header: 'Tür',
      render: (item) => (
        <CellText main={subscriptionTypeLabel[item.subscription_type]} sub={scope(item)} />
      ),
    },
    {
      key: 'period',
      header: 'Dönem',
      render: (item) => `${formatDate(item.starts_on)} – ${formatDate(item.ends_on)}`,
    },
    {
      key: 'payment',
      header: 'Ödeme',
      render: (item) => (
        <Badge tone={paymentStatusTone[item.payment_status]}>
          {paymentStatusLabel[item.payment_status]}
        </Badge>
      ),
    },
    {
      key: 'status',
      header: 'Durum',
      render: (item) => {
        const state = stateBadge(item)
        return <Badge tone={state.tone}>{state.label}</Badge>
      },
    },
    {
      key: 'actions',
      header: 'İşlemler',
      align: 'actions',
      render: (item) => (
        <Button
          variant="ghost"
          aria-label={`${item.member_name}: abonelik ayrıntısı`}
          onClick={() => onOpen(item)}
        >
          Ayrıntı
        </Button>
      ),
    },
  ]
  return (
    <Table
      columns={columns}
      rows={items}
      rowKey={(item) => item.subscription_id}
      caption="Abonelik listesi"
    />
  )
}
