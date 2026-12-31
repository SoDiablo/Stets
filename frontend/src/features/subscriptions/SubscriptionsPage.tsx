/**
 * Abonelikler — container (P3-L1, #125): list, detail and "Yeni Abonelik" on the real staff API.
 *
 * NOT ROUTED YET: the route (/abonelikler), the sidebar entry, the permission and the staff link
 * in notifications/target.ts are shared files and wait for Kusai; the backend router waits for
 * its registration in app/main.py. Until both are in place nothing renders this page.
 * The detail opens in place of the list (no /abonelikler/:id route before that approval).
 */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError } from '../../shared/api/client'
import { Button } from '../../shared/ui/Button'
import { Page } from '../../shared/ui/Page'
import { useToast } from '../../shared/ui/toast-context'
import { facilitiesApi, facilityKeys } from '../facilities/api'
import { memberKeys, membersApi } from '../members/api'
import { subscriptionKeys, subscriptionsApi } from './api'
import { SubscriptionDetail } from './SubscriptionDetail'
import { SubscriptionFormModal, type MemberSearch } from './SubscriptionFormModal'
import { SubscriptionsView } from './SubscriptionsView'
import { EMPTY_FILTERS, type RemoteData, type SubscriptionFilters } from './types'

const ALL_FACILITIES = { q: '', status: '', availableOnly: false, page: 1 } as const
const MAX_PAGE_SIZE = 100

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
  const [memberQuery, setMemberQuery] = useState('')
  const members = useQuery({
    queryKey: memberKeys.list(memberQuery, 1),
    queryFn: ({ signal }) => membersApi.list(memberQuery, 1, signal),
    enabled: memberQuery !== '',
  })
  // Areas only feed the fixed-hour preview (that type cannot be saved yet).
  const facilities = useQuery({
    queryKey: facilityKeys.list({ ...ALL_FACILITIES }),
    queryFn: ({ signal }) => facilitiesApi.list({ ...ALL_FACILITIES }, signal, MAX_PAGE_SIZE),
  })
  const create = useMutation({
    mutationFn: subscriptionsApi.create,
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: subscriptionKeys.all })
      toast.show(`Abonelik tanımlandı: ${saved.member_name}.`)
    },
  })

  let memberSearch: MemberSearch | null = null
  if (memberQuery !== '') {
    memberSearch = {
      query: memberQuery,
      state: members.isError ? 'error' : members.data ? 'success' : 'pending',
      // Only active Üye accounts can hold a subscription (the backend checks it again).
      options: (members.data?.items ?? [])
        .filter((member) => member.is_active)
        .map(({ user_id, full_name, email }) => ({ user_id, full_name, email })),
    }
  }

  return (
    <SubscriptionFormModal
      onClose={onClose}
      onSubmit={(body) => create.mutateAsync(body)}
      onMemberSearch={setMemberQuery}
      members={memberSearch}
      facilities={(facilities.data?.items ?? []).map(({ facility_id, name }) => ({
        facility_id,
        name,
      }))}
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
        <Button variant="secondary" onClick={onBack}>
          Listeye Dön
        </Button>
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
