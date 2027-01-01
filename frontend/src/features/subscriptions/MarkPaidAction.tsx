/**
 * "Ödendi Olarak İşaretle" with its confirmation (P3-L2, #126). Only for staff screens (Yönetici,
 * Teknik Personel); the server refuses everybody else with 403. Shows nothing once paid: there is
 * no reversal. After the answer every subscription query and the dashboard are refreshed, also
 * after a 409 (somebody else marked it in the meantime).
 */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { createPortal } from 'react-dom'
import { ApiError } from '../../shared/api/client'
import type { PaymentStatus } from '../../shared/labels/tr'
import { Button } from '../../shared/ui/Button'
import { ConfirmDialog } from '../../shared/ui/Modal'
import { useToast } from '../../shared/ui/toast-context'
import { dashboardKeys } from '../dashboard/api'
import { paymentApi, SUBSCRIPTION_QUERIES, type PaymentResult } from './payment-api'

export interface MarkPaidActionProps {
  subscriptionId: number
  paymentStatus: PaymentStatus
  memberName: string
  /** What is being paid, e.g. "Paket, 02.01.2027 – 01.02.2027". */
  summary: string
  onPaid?: (result: PaymentResult) => void
}

export const MARK_PAID_LABEL = 'Ödendi Olarak İşaretle'

export function MarkPaidAction({
  subscriptionId,
  paymentStatus,
  memberName,
  summary,
  onPaid,
}: MarkPaidActionProps) {
  const toast = useToast()
  const queryClient = useQueryClient()
  const [confirming, setConfirming] = useState(false)
  const markPaid = useMutation({
    mutationFn: () => paymentApi.markPaid(subscriptionId),
    onSuccess: (result) => {
      toast.show(`Ödeme kaydedildi: ${memberName}.`)
      onPaid?.(result)
    },
    onError: (error) =>
      toast.show(
        error instanceof ApiError ? error.message : 'Ödeme durumu güncellenemedi.',
        'error',
      ),
    onSettled: () => {
      setConfirming(false)
      return Promise.all([
        queryClient.invalidateQueries({ queryKey: SUBSCRIPTION_QUERIES }),
        queryClient.invalidateQueries({ queryKey: dashboardKeys.summary }),
      ])
    },
  })

  if (paymentStatus === 'ODENDI') return null
  return (
    <>
      <Button
        variant="secondary"
        aria-label={`${memberName}: ${MARK_PAID_LABEL}`}
        onClick={() => setConfirming(true)}
      >
        {MARK_PAID_LABEL}
      </Button>
      {/* Portal: in the list the button sits in a table cell whose nowrap / right alignment the
          dialog would inherit (cut-off text). */}
      {createPortal(
        <ConfirmDialog
          open={confirming}
          title="Ödeme alındı olarak kaydedilsin mi?"
          confirmLabel={MARK_PAID_LABEL}
          tone="primary"
          busy={markPaid.isPending}
          onConfirm={() => markPaid.mutate()}
          onCancel={() => setConfirming(false)}
        >
          {memberName}: {summary}. Durum &quot;Ödendi&quot; olur; işlemi yapan ve zaman denetim
          kaydına yazılır. Bu işlem geri alınamaz.
        </ConfirmDialog>,
        document.body,
      )}
    </>
  )
}
