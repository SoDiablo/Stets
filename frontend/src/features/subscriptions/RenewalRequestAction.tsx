/**
 * "Aboneliği Yenile" with its confirmation, for the member's Aboneliğim screen (P3-L3, #127).
 *
 * Prepared here, in the subscriptions feature: Aboneliğim (features/members) belongs to the member
 * panel (P3-K2) and shows it after one line is added there, once the renewal rules are confirmed
 * (SORULAR – #127). The server decides the new period (provisional rule); the dialog therefore
 * does not promise dates, and the success message shows the dates the server returned.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { createPortal } from 'react-dom'
import { ApiError } from '../../shared/api/client'
import { formatDate } from '../../shared/format'
import { Button } from '../../shared/ui/Button'
import { ConfirmDialog } from '../../shared/ui/Modal'
import { useToast } from '../../shared/ui/toast-context'
import { MEMBER_QUERIES, renewalApi, type RenewalResult } from './renewal-api'

export interface RenewalRequestActionProps {
  subscriptionId: number
  /** What is renewed, e.g. "Paket, 02.01.2027 – 31.01.2027". */
  summary: string
  /** Hide the button once a request exists (`renewal_requested` of /me/subscriptions). */
  requested: boolean
  onRequested?: (result: RenewalResult) => void
}

export const RENEW_LABEL = 'Aboneliği Yenile'

export function RenewalRequestAction({
  subscriptionId,
  summary,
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
          {summary}. Bir sonraki dönem açılır; ödemeyi danışmada yaptığınızda &quot;Ödendi&quot;
          olarak görünür, o zamana kadar &quot;Ödeme bekleniyor&quot; yazar.
        </ConfirmDialog>,
        document.body,
      )}
    </>
  )
}
