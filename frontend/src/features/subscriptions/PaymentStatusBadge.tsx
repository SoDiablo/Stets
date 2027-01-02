/** "Ödeme bekleniyor" (warning) / "Ödendi" (success) — P3-L2 (#126). */
import { paymentStatusLabel, paymentStatusTone, type PaymentStatus } from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'

export function PaymentStatusBadge({ status }: { status: PaymentStatus }) {
  return <Badge tone={paymentStatusTone[status]}>{paymentStatusLabel[status]}</Badge>
}
