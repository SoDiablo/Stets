/**
 * "Hurda Talepleri" card of Arıza Takibi (UI-3). Owner of the screen: Hilana.
 * Waiting scrap requests as a table. P3-L4 (#128, SRS v2.0): the Depo Sorumlusu decides -
 * Onayla approves, Reddet asks for the reason the backend requires ("Ret gerekçesi zorunludur").
 * The Yönetici still sees the list, without the actions. The requester's name comes with each
 * request, so the card never calls the Yönetici-only user list.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError } from '../../shared/api/client'
import { formatDateTime, formatNumber } from '../../shared/format'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Field, Textarea } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import { Table, type Column } from '../../shared/ui/Table'
import { useToast } from '../../shared/ui/toast-context'
import { faultKeys, faultsApi, type ScrapRequest } from './api'
import styles from './Faults.module.css'

const STALE = 5 * 60 * 1000

function failureOf(error: unknown): ApiError {
  return error instanceof ApiError
    ? error
    : new ApiError(0, { code: 'UNKNOWN', message: 'Beklenmeyen bir hata oluştu.' })
}

export interface ScrapRequestsCardProps {
  onOpenFault: (faultId: number) => void
  /** Depo Sorumlusu: Onayla / Reddet. Without it the list is read-only (Yönetici). */
  canDecide: boolean
}

export function ScrapRequestsCard({ onOpenFault, canDecide }: ScrapRequestsCardProps) {
  const toast = useToast()
  const queryClient = useQueryClient()
  const [rejecting, setRejecting] = useState<ScrapRequest | null>(null)
  const [note, setNote] = useState('')
  const [failure, setFailure] = useState<ApiError | null>(null)

  const requests = useQuery({
    queryKey: faultKeys.scrapRequests,
    queryFn: ({ signal }) => faultsApi.scrapRequests('BEKLIYOR', signal),
  })
  const hasRequests = (requests.data?.length ?? 0) > 0
  const equipmentNames = useQuery({
    queryKey: faultKeys.equipmentNames,
    queryFn: ({ signal }) => faultsApi.equipmentNames(signal),
    enabled: hasRequests,
    staleTime: STALE,
  })

  const decide = useMutation({
    mutationFn: ({ id, approve, reason }: { id: number; approve: boolean; reason?: string }) =>
      approve ? faultsApi.approveScrap(id) : faultsApi.rejectScrap(id, reason),
    onSuccess: (saved) => {
      // The fault, the unusable list and the requests all change after a decision.
      void queryClient.invalidateQueries({ queryKey: faultKeys.all })
      toast.show(
        saved.status === 'REDDEDILDI'
          ? `Arıza #${saved.fault_id}: hurda talebi reddedildi.`
          : `Arıza #${saved.fault_id}: hurda talebi onaylandı.`,
      )
      setRejecting(null)
      setNote('')
      setFailure(null)
    },
    onError: (error) => setFailure(failureOf(error)),
  })

  const closeReject = () => {
    if (decide.isPending) return
    setRejecting(null)
    setNote('')
    setFailure(null)
  }

  const columns: Column<ScrapRequest>[] = [
    {
      key: 'fault',
      header: 'Arıza',
      render: (request) => (
        <button
          type="button"
          className={styles.linkButton}
          onClick={() => onOpenFault(request.fault_id)}
        >
          Arıza #{request.fault_id}
        </button>
      ),
    },
    {
      key: 'product',
      header: 'Ürün',
      render: (request) =>
        equipmentNames.data?.[request.equipment_id] ?? `Ürün #${request.equipment_id}`,
    },
    {
      key: 'quantity',
      header: 'Miktar',
      render: (request) => `${formatNumber(request.quantity)} adet`,
    },
    { key: 'reason', header: 'Gerekçe', render: (request) => request.reason },
    {
      key: 'requested_by',
      header: 'Talep eden',
      render: (request) => request.requested_by_name ?? `Kullanıcı #${request.requested_by}`,
    },
    {
      key: 'requested_at',
      header: 'Tarih',
      render: (request) => (
        <span className={styles.nowrap}>{formatDateTime(request.requested_at)}</span>
      ),
    },
  ]
  if (canDecide) {
    columns.push({
      key: 'actions',
      header: 'İşlem',
      align: 'actions',
      render: (request) => (
        <div className={styles.actions}>
          <Button
            aria-label={`Arıza #${request.fault_id}: hurda talebini onayla`}
            onClick={() => {
              setFailure(null)
              decide.mutate({ id: request.request_id, approve: true })
            }}
            disabled={decide.isPending}
          >
            Onayla
          </Button>
          <Button
            variant="secondary"
            aria-label={`Arıza #${request.fault_id}: hurda talebini reddet`}
            onClick={() => {
              setFailure(null)
              setRejecting(request)
            }}
            disabled={decide.isPending}
          >
            Reddet
          </Button>
        </div>
      ),
    })
  }

  let body
  if (requests.isPending) {
    body = <Skeleton lines={3} label="Hurda talepleri yükleniyor" />
  } else if (requests.isError) {
    body = (
      <ErrorState onRetry={() => void requests.refetch()}>
        {requests.error instanceof ApiError ? requests.error.message : undefined}
      </ErrorState>
    )
  } else if (!hasRequests) {
    body = (
      <EmptyState title="Bekleyen hurda talebi yok" level={3}>
        {canDecide
          ? 'Teknik Personelin gönderdiği hurda talepleri onayınız için burada listelenir.'
          : 'Teknik Personelin gönderdiği hurda talepleri burada listelenir; onay ve ret Depo Sorumlusundadır.'}
      </EmptyState>
    )
  } else {
    body = (
      <Table
        columns={columns}
        rows={requests.data ?? []}
        rowKey={(request) => request.request_id}
        caption="Bekleyen hurda talepleri"
      />
    )
  }

  return (
    <Card id="hurda-talepleri">
      <div className={`${styles.listHead} ${styles.listHeadAlone}`}>
        <h2 className={styles.cardTitle}>Hurda Talepleri</h2>
      </div>
      {failure && rejecting === null ? (
        <div className={styles.cardAlert}>
          <InlineAlert tone="danger" title="Hurda talebi işlenemedi. " rule={failure.rule}>
            {failure.message}
          </InlineAlert>
        </div>
      ) : null}
      {body}

      {rejecting ? (
        <Modal
          open
          onClose={closeReject}
          title={`Arıza #${rejecting.fault_id}: hurda talebini reddet`}
          footer={
            <>
              <Button variant="secondary" onClick={closeReject} disabled={decide.isPending}>
                Vazgeç
              </Button>
              <Button
                variant="danger"
                onClick={() =>
                  decide.mutate({ id: rejecting.request_id, approve: false, reason: note.trim() })
                }
                disabled={!note.trim()}
                busy={decide.isPending}
                busyText="Kaydediliyor…"
              >
                Reddet
              </Button>
            </>
          }
        >
          <div className={styles.form}>
            {failure ? (
              <InlineAlert tone="danger" title="Talep reddedilemedi. " rule={failure.rule}>
                {failure.message}
              </InlineAlert>
            ) : null}
            <Field label="Ret gerekçesi" hint="Zorunlu; denetim kaydına yazılır.">
              <Textarea
                rows={3}
                value={note}
                onChange={(event) => setNote(event.target.value)}
                autoFocus
              />
            </Field>
          </div>
        </Modal>
      ) : null}
    </Card>
  )
}
