/** "Yenile" of staff on Abonelik Ayrıntısı (#180): the same renewal as the member's own request,
 * the server applies the same rules. The dates and the price are what it would open today. */
import { useId } from 'react'
import { formatDate, formatMoney } from '../../shared/format'
import { planTitle } from './labels'
import { FormDialog } from './PaymentDialogs'
import { renewalApi } from './renewal-api'
import type { SubscriptionDetailData } from './types'
import { useSubscriptionAction } from './use-subscription-action'

export function RenewDialog({
  item,
  onClose,
  onRenewed,
}: {
  item: SubscriptionDetailData
  onClose: () => void
  /** Called with the id of the new period. */
  onRenewed: (subscriptionId: number) => void
}) {
  const formId = useId()
  const { starts_on, ends_on, price } = item.next_period
  const renew = useSubscriptionAction(
    () => renewalApi.request(item.subscription_id),
    `Abonelik yenilendi: ${item.member_name}.`,
    (result) => onRenewed(result.subscription_id),
  )
  return (
    <FormDialog
      title="Abonelik yenilensin mi?"
      formId={formId}
      action="Yenile"
      saving={renew.isPending}
      error={renew.error}
      onClose={onClose}
      onSubmit={(event) => {
        event.preventDefault()
        renew.mutate(undefined)
      }}
    >
      <p>
        {item.member_name}, {planTitle(item)}
      </p>
      <p>
        <strong>
          Yeni dönem: {formatDate(starts_on)} – {formatDate(ends_on)}
        </strong>
        {price !== null ? `, ödenecek tutar: ${formatMoney(price)}` : ''}
      </p>
      <p>
        Yeni dönem “Ödeme bekleniyor” olarak açılır ve üyeye bildirim gider.
        {item.subscription_type === 'SABIT_SAAT'
          ? ' Sabit saatin bütün haftaları ayrılır; bir tarih doluysa yenileme yapılmaz.'
          : ''}
      </p>
    </FormDialog>
  )
}
