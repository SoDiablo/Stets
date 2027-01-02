/**
 * "Aboneliği Yenile" with its confirmation, for the member's Aboneliğim screen (P3-L3, #127).
 *
 * The server works out the new period; the dialog shows its dates before the member confirms, and
 * the success message the dates that were really opened.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { createPortal } from 'react-dom'
import { ApiError } from '../../shared/api/client'
import { formatDate, formatMoney } from '../../shared/format'
import { Button } from '../../shared/ui/Button'
import { ConfirmDialog } from '../../shared/ui/Modal'
import { useToast } from '../../shared/ui/toast-context'
import { MEMBER_QUERIES, renewalApi, type RenewalResult } from './renewal-api'

export interface RenewalRequestActionProps {
  subscriptionId: number
  /** What is renewed, e.g. "Paket abonelik". */
  name: string
  nextPeriod: { starts_on: string; ends_on: string; price?: string | null }
  /** Hide the button once a request exists (`renewal_requested` of /me/subscriptions). */
  requested: boolean
  onRequested?: (result: RenewalResult) => void
}

export const RENEW_LABEL = 'Aboneliği Yenile'

export function RenewalRequestAction({
  subscriptionId,
  name,
  nextPeriod,
  requested,
  onRequested,
}: RenewalRequestActionProps) {
  const toast = useToast()
  const queryClient = useQueryClient()
  const [confirming, setConfirming] = useState(false)
  const renew = useMutation({
    mutationFn: () => renewalApi.request(subscriptionId),
    onSuccess: (result) => {
      toast.show(
        `Yenileme talebiniz alındı. Yeni dönem: ${formatDate(result.starts_on)} – ${formatDate(result.ends_on)}.`,
      )
      onRequested?.(result)
    },
    onError: (error) =>
      toast.show(
        error instanceof ApiError ? error.message : 'Yenileme talebi gönderilemedi.',
        'error',
      ),
    onSettled: () => {
      setConfirming(false)
      return queryClient.invalidateQueries({ queryKey: MEMBER_QUERIES })
    },
  })

  if (requested) return null
  return (
    <>
      <Button variant="primary" onClick={() => setConfirming(true)}>
        {RENEW_LABEL}
      </Button>
      {createPortal(
        <ConfirmDialog
          open={confirming}
          title="Aboneliğiniz yenilensin mi?"
          confirmLabel={RENEW_LABEL}
          tone="primary"
          busy={renew.isPending}
          onConfirm={() => renew.mutate()}
          onCancel={() => setConfirming(false)}
        >
          <strong>
            Yeni dönem: {formatDate(nextPeriod.starts_on)} – {formatDate(nextPeriod.ends_on)}
          </strong>{' '}
          ({name}
          {nextPeriod.price ? `, ödenecek tutar: ${formatMoney(nextPeriod.price)}` : ''}). Ödemeyi
          danışmada yaptığınızda &quot;Ödendi&quot; olarak görünür, o zamana kadar &quot;Ödeme
          bekleniyor&quot; yazar.
        </ConfirmDialog>,
        document.body,
      )}
    </>
  )
}
