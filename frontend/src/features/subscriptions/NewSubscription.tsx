/** "Yeni Abonelik" on the real API: from Abonelikler, and after a member account was opened. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useToast } from '../../shared/ui/toast-context'
import type { Member } from '../members/api'
import { reservationKeys, reservationsApi } from '../reservations/api'
import { subscriptionKeys, subscriptionsApi } from './api'
import { paymentKeys } from './payment-api'
import { SubscriptionFormModal } from './SubscriptionFormModal'

export function NewSubscription({ member, onClose }: { member?: Member; onClose: () => void }) {
  const toast = useToast()
  const queryClient = useQueryClient()
  // A fixed-hour subscription books its area every week: only areas that can be booked.
  const areas = useQuery({
    queryKey: reservationKeys.areas,
    queryFn: ({ signal }) => reservationsApi.areas(signal),
  })
  const create = useMutation({
    mutationFn: subscriptionsApi.create,
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: subscriptionKeys.all })
      void queryClient.invalidateQueries({ queryKey: paymentKeys.all })
      toast.show(`Abonelik tanımlandı: ${saved.member_name}.`)
    },
  })
  const createFixed = useMutation({
    mutationFn: subscriptionsApi.createFixed,
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: subscriptionKeys.all })
      void queryClient.invalidateQueries({ queryKey: paymentKeys.all })
      void queryClient.invalidateQueries({ queryKey: reservationKeys.all })
      toast.show(`Sabit saat aboneliği açıldı: ${saved.reservation_count} randevu oluşturuldu.`)
    },
  })

  return (
    <SubscriptionFormModal
      member={member}
      onClose={onClose}
      onSubmit={(body) => create.mutateAsync(body)}
      onSubmitFixed={(body) => createFixed.mutateAsync(body)}
      onPreview={subscriptionsApi.previewFixed}
      areas={(areas.data ?? []).map(({ facility_id, name }) => ({ facility_id, name }))}
    />
  )
}
