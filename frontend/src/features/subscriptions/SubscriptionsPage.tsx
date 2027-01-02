/**
 * Abonelikler — /abonelikler (P3-L1, #125) for Yönetici and Teknik Personel: list, detail and
 * "Yeni Abonelik" on the real staff API. The detail opens in place of the list.
 */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError } from '../../shared/api/client'
import { Button } from '../../shared/ui/Button'
import { Page } from '../../shared/ui/Page'
import { useToast } from '../../shared/ui/toast-context'
import { reservationKeys, reservationsApi } from '../reservations/api'
import { subscriptionKeys, subscriptionsApi } from './api'
import { paymentSummary } from './labels'
import { MarkPaidAction } from './MarkPaidAction'
import { SubscriptionDetail } from './SubscriptionDetail'
import { SubscriptionFormModal } from './SubscriptionFormModal'
import { SubscriptionsView } from './SubscriptionsView'
import { EMPTY_FILTERS, type RemoteData, type SubscriptionFilters } from './types'

/** react-query state → the views' RemoteData. */
function remote<T>(query: {
  data: T | undefined
  isError: boolean
  error: unknown
  isFetching: boolean
  refetch: () => unknown
}): RemoteData<T> {
  if (query.data !== undefined) {
    return { state: 'success', data: query.data, refreshing: query.isFetching }
  }
  if (query.isError) {
    return {
      state: 'error',
      message: query.error instanceof ApiError ? query.error.message : undefined,
      onRetry: () => void query.refetch(),
    }
  }
  return { state: 'pending' }
}

function NewSubscription({ onClose }: { onClose: () => void }) {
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
      toast.show(`Abonelik tanımlandı: ${saved.member_name}.`)
    },
  })
  const createFixed = useMutation({
    mutationFn: subscriptionsApi.createFixed,
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: subscriptionKeys.all })
      void queryClient.invalidateQueries({ queryKey: reservationKeys.all })
      toast.show(`Sabit saat aboneliği açıldı: ${saved.reservation_count} randevu oluşturuldu.`)
    },
  })

  return (
    <SubscriptionFormModal
      onClose={onClose}
      onSubmit={(body) => create.mutateAsync(body)}
      onSubmitFixed={(body) => createFixed.mutateAsync(body)}
      onPreview={subscriptionsApi.previewFixed}
      areas={(areas.data ?? []).map(({ facility_id, name }) => ({ facility_id, name }))}
    />
  )
}

function DetailPage({ id, onBack }: { id: number; onBack: () => void }) {
  const detail = useQuery({
    queryKey: subscriptionKeys.detail(id),
    queryFn: ({ signal }) => subscriptionsApi.get(id, signal),
  })
  return (
    <Page
      title="Abonelik Ayrıntısı"
      breadcrumb={[{ label: 'Abonelikler' }, { label: 'Abonelik Ayrıntısı' }]}
      actions={
        <>
          {detail.data ? (
            <MarkPaidAction
              subscriptionId={detail.data.subscription_id}
              paymentStatus={detail.data.payment_status}
              memberName={detail.data.member_name}
              summary={paymentSummary(detail.data)}
            />
          ) : null}
          <Button variant="secondary" onClick={onBack}>
            Listeye Dön
          </Button>
        </>
      }
    >
      <SubscriptionDetail detail={remote(detail)} />
    </Page>
  )
}

export function SubscriptionsPage() {
  const [filters, setFilters] = useState<SubscriptionFilters>(EMPTY_FILTERS)
  const [page, setPage] = useState(1)
  const [openId, setOpenId] = useState<number | null>(null)
  const [creating, setCreating] = useState(false)
  const list = useQuery({
    queryKey: subscriptionKeys.list(filters, page),
    queryFn: ({ signal }) => subscriptionsApi.list(filters, page, signal),
    placeholderData: keepPreviousData,
    enabled: openId === null,
  })

  if (openId !== null) {
    return <DetailPage id={openId} onBack={() => setOpenId(null)} />
  }
  return (
    <>
      <SubscriptionsView
        list={remote(list)}
        filters={filters}
        onFiltersChange={(next) => {
          setFilters(next)
          setPage(1)
        }}
        onPageChange={setPage}
        onCreate={() => setCreating(true)}
        onOpen={(item) => setOpenId(item.subscription_id)}
      />
      {creating ? <NewSubscription onClose={() => setCreating(false)} /> : null}
    </>
  )
}
