/** Ödendi / Kısmi ödendi / Ödeme bekleniyor / Gecikti (#175). */
import { paymentStateLabel, paymentStateTone, type PaymentState } from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'

export function PaymentStateBadge({ state }: { state: PaymentState }) {
  return <Badge tone={paymentStateTone[state]}>{paymentStateLabel[state]}</Badge>
}
