/** The payment button of a subscription: with a price it records an amount, an old one without a
 * price can only be marked as paid (P3-L2). Nothing once it is paid. */
import { useState } from 'react'
import { Button } from '../../shared/ui/Button'
import { paymentSummary } from './labels'
import { MarkPaidAction } from './MarkPaidAction'
import { PaymentDialog } from './PaymentDialogs'
import type { SubscriptionListItem } from './types'

export function PayAction({
  item,
  label = 'Ödeme Kaydet',
}: {
  item: SubscriptionListItem
  label?: string
}) {
  const [open, setOpen] = useState(false)
  if (item.price === null) {
    return (
      <MarkPaidAction
        subscriptionId={item.subscription_id}
        paymentStatus={item.payment_status}
        memberName={item.member_name}
        summary={paymentSummary(item)}
      />
    )
  }
  if (item.payment_status === 'ODENDI') return null
  return (
    <>
      <Button
        variant="secondary"
        aria-label={`${item.member_name}: ${label}`}
        onClick={() => setOpen(true)}
      >
        {label}
      </Button>
      {open ? (
        <PaymentDialog subscriptionId={item.subscription_id} onClose={() => setOpen(false)} />
      ) : null}
    </>
  )
}
