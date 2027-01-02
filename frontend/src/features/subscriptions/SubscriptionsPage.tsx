/**
 * Abonelikler — /abonelikler (P3-L1, #125) for Yönetici and Teknik Personel: list, detail and
 * "Yeni Abonelik" on the real staff API. The detail opens in place of the list.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { usePermission } from '../../shared/hooks/useAuth'
import { Button } from '../../shared/ui/Button'
import { EditIcon } from '../../shared/ui/icons'
import { Page } from '../../shared/ui/Page'
import { subscriptionKeys, subscriptionsApi } from './api'
import { EditSubscriptionModal, EndSubscriptionDialog } from './EditSubscriptionModal'
import { NewSubscription } from './NewSubscription'
import { PayAction } from './PayAction'
import { CorrectionDialog, PaymentDialog } from './PaymentDialogs'
import { canRenew } from './renewal-api'
import { RenewDialog } from './RenewDialog'
import { SubscriptionDetail } from './SubscriptionDetail'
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

type Dialog =
  { kind: 'edit' | 'pay' | 'end' | 'renew' } | { kind: 'correct'; paymentId?: number } | null

function DetailPage({
  id,
  onBack,
  onOpen,
}: {
  id: number
  onBack: () => void
  onOpen: (id: number) => void
}) {
  const [dialog, setDialog] = useState<Dialog>(null)
  const isManager = usePermission().hasRole('YONETICI')
  const detail = useQuery({
    queryKey: subscriptionKeys.detail(id),
    queryFn: ({ signal }) => subscriptionsApi.get(id, signal),
  })
  const item = detail.data
  const close = () => setDialog(null)
  const payable = item && item.price !== null && item.payment_status !== 'ODENDI'
  const correctable = isManager && Number(item?.paid_total) > 0
  return (
    <Page
      title="Abonelik Ayrıntısı"
      breadcrumb={[{ label: 'Abonelikler' }, { label: 'Abonelik Ayrıntısı' }]}
      actions={
        <>
          {item ? (
            <>
              {canRenew(item) ? (
                <Button variant="primary" onClick={() => setDialog({ kind: 'renew' })}>
                  Yenile
                </Button>
              ) : null}
              <PayAction
                item={item}
                // The period a renewal opened: the payment is what confirms it.
                label={
                  item.renews_subscription_id !== null && Number(item.paid_total) === 0
                    ? 'Yenilemeyi Onayla'
                    : undefined
                }
              />
              <Button
                variant="secondary"
                icon={<EditIcon />}
                onClick={() => setDialog({ kind: 'edit' })}
              >
                Aboneliği Düzenle
              </Button>
            </>
          ) : null}
          <Button variant="secondary" onClick={onBack}>
            Listeye Dön
          </Button>
        </>
      }
    >
      <SubscriptionDetail
        detail={remote(detail)}
        onCorrect={isManager ? (paymentId) => setDialog({ kind: 'correct', paymentId }) : undefined}
      />
      {item && dialog?.kind === 'edit' ? (
        <EditSubscriptionModal
          item={item}
          onClose={close}
          onPay={payable ? () => setDialog({ kind: 'pay' }) : undefined}
          onCorrect={correctable ? () => setDialog({ kind: 'correct' }) : undefined}
          onEnd={
            isManager && item.status === 'AKTIF' ? () => setDialog({ kind: 'end' }) : undefined
          }
        />
      ) : null}
      {dialog?.kind === 'pay' ? <PaymentDialog subscriptionId={id} onClose={close} /> : null}
      {dialog?.kind === 'correct' ? (
        <CorrectionDialog subscriptionId={id} paymentId={dialog.paymentId} onClose={close} />
      ) : null}
      {item && dialog?.kind === 'renew' ? (
        <RenewDialog
          item={item}
          onClose={close}
          onRenewed={(newId) => {
            close()
            onOpen(newId)
          }}
        />
      ) : null}
      {item && dialog?.kind === 'end' ? (
        <EndSubscriptionDialog item={item} onClose={close} />
      ) : null}
    </Page>
  )
}

/** Query parameter of the open subscription, so Ödemeler can link to it. */
const OPEN_PARAM = 'kayit'

export function SubscriptionsPage() {
  const [filters, setFilters] = useState<SubscriptionFilters>(EMPTY_FILTERS)
  const [page, setPage] = useState(1)
  const [params, setParams] = useSearchParams()
  const openId = Number(params.get(OPEN_PARAM)) || null
  // "Yeni Abonelik" on the dashboard opens the form with ?yeni=1.
  const [creating, setCreating] = useState(params.get('yeni') === '1')
  const list = useQuery({
    queryKey: subscriptionKeys.list(filters, page),
    queryFn: ({ signal }) => subscriptionsApi.list(filters, page, signal),
    placeholderData: keepPreviousData,
    enabled: openId === null,
  })

  if (openId !== null) {
    return (
      <DetailPage
        id={openId}
        onBack={() => setParams({})}
        onOpen={(id) => setParams({ [OPEN_PARAM]: String(id) })}
      />
    )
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
        onOpen={(item) => setParams({ [OPEN_PARAM]: String(item.subscription_id) })}
      />
      {creating ? <NewSubscription onClose={() => setCreating(false)} /> : null}
    </>
  )
}
