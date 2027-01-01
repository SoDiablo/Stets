/**
 * Fault detail with the next status step (FR-34). Owner: Hilana (hilananassar) — [F5] #21.
 *
 * Only Teknik Personel moves a fault, one step at a time: İncelemeye Al → Onarıma Al →
 * Çözüldü Olarak Kapat. Çözüldü and Hurda are final. Other roles see the detail only.
 * [F6] #22: closing an equipment fault returns its units to usable stock (the toast says so).
 * UI-6 / F2: the scrap request history is shown to every role.
 * UI-6 / F6: the status order line shows where the fault is.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError } from '../../shared/api/client'
import { formatDateTime, formatNumber } from '../../shared/format'
import { usePermission } from '../../shared/hooks/useAuth'
import {
  faultSeverityLabel,
  faultSeverityTone,
  faultStatusLabel,
  faultStatusTone,
} from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Button } from '../../shared/ui/Button'
import { Field, Textarea } from '../../shared/ui/Field'
import { NumberField } from '../../shared/ui/NumberField'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { ErrorState, Skeleton } from '../../shared/ui/States'
import { useToast } from '../../shared/ui/toast-context'
import { facilityKeys } from '../facilities/api'
import {
  NEXT_STEP,
  faultKeys,
  faultTargetName,
  faultsApi,
  roomFaultDegreeLabel,
  type Fault,
} from './api'
import styles from './Faults.module.css'

/** UI-6 / F6: the status order, with the label of each step. */
const STATUS_ORDER: { status: 'ACIK' | 'INCELEMEDE' | 'ONARIMDA' | 'COZULDU'; label: string }[] = [
  { status: 'ACIK', label: 'Açık' },
  { status: 'INCELEMEDE', label: 'İncelemede' },
  { status: 'ONARIMDA', label: 'Onarımda' },
  { status: 'COZULDU', label: 'Çözüldü' },
]

/** The status labels of a scrap request (UI-6 / F2). */
const SCRAP_STATUS_LABELS: Record<
  string,
  { label: string; tone: 'warning' | 'success' | 'neutral' }
> = {
  BEKLIYOR: { label: 'Bekliyor', tone: 'warning' },
  ONAYLANDI: { label: 'Onaylandı', tone: 'success' },
  REDDEDILDI: { label: 'Reddedildi', tone: 'neutral' },
}

export interface FaultDetailModalProps {
  faultId: number
  onClose: () => void
}

export function FaultDetailModal({ faultId, onClose }: FaultDetailModalProps) {
  const { hasRole } = usePermission()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [note, setNote] = useState('')
  const [scrapReason, setScrapReason] = useState('')
  // UI-6 / F1: the quantity is a string while typing.
  const [scrapQuantity, setScrapQuantity] = useState('1')
  const [failure, setFailure] = useState<ApiError | null>(null)
  const [scrapFailure, setScrapFailure] = useState<ApiError | null>(null)

  const fault = useQuery({
    queryKey: faultKeys.detail(faultId),
    queryFn: ({ signal }) => faultsApi.get(faultId, signal),
  })
  const step = fault.data ? NEXT_STEP[fault.data.status] : undefined
  const canMove = hasRole('TEKNIK_PERSONEL') && step !== undefined

  const move = useMutation({
    mutationFn: () => faultsApi.transition(faultId, step!.to, note.trim() || undefined),
    onSuccess: (saved) => {
      queryClient.setQueryData(faultKeys.detail(faultId), saved)
      void queryClient.invalidateQueries({ queryKey: faultKeys.all })
      void queryClient.invalidateQueries({ queryKey: facilityKeys.all })
      // [F6] #22: a repaired equipment fault returns its units to usable stock (FR-36).
      const restored =
        saved.status === 'COZULDU' && saved.target === 'EKIPMAN' && saved.affected_qty
          ? ` ${formatNumber(saved.affected_qty)} adet kullanılabilir stoğa döndü.`
          : ''
      toast.show(`Arıza ${saved.fault_id}: ${faultStatusLabel[saved.status]}.${restored}`)
      setNote('')
      setFailure(null)
    },
    onError: (error) =>
      setFailure(
        error instanceof ApiError
          ? error
          : new ApiError(0, { code: 'UNKNOWN', message: 'Beklenmeyen bir hata oluştu.' }),
      ),
  })
  const scrapRequest = useMutation({
    mutationFn: () =>
      faultsApi.requestScrap(faultId, Number.parseInt(scrapQuantity, 10) || 1, scrapReason.trim()),
    onSuccess: () => {
      toast.show('Hurda talebi oluşturuldu.')
      setScrapReason('')
      setScrapFailure(null)
      // UI-6 / F2: the fault detail and the list show the new request at once.
      void queryClient.invalidateQueries({ queryKey: faultKeys.detail(faultId) })
      void queryClient.invalidateQueries({ queryKey: faultKeys.all })
    },
    onError: (error) =>
      setScrapFailure(
        error instanceof ApiError
          ? error
          : new ApiError(0, { code: 'UNKNOWN', message: 'Beklenmeyen bir hata oluştu.' }),
      ),
  })

  return (
    <Modal
      open
      onClose={move.isPending ? () => undefined : onClose}
      title={`Arıza ${faultId}`}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={move.isPending}>
            Kapat
          </Button>
          {canMove ? (
            <Button onClick={() => move.mutate()} busy={move.isPending} busyText="Kaydediliyor…">
              {step.label}
            </Button>
          ) : null}
          {hasRole('TEKNIK_PERSONEL') &&
          fault.data?.target === 'EKIPMAN' &&
          fault.data.status !== 'COZULDU' &&
          fault.data.status !== 'HURDA' &&
          !fault.data.scrap_requests?.some((request) => request.status === 'BEKLIYOR') ? (
            <Button
              variant="secondary"
              onClick={() => scrapRequest.mutate()}
              disabled={!scrapReason.trim() || scrapRequest.isPending}
            >
              Hurda Talebi Gönder
            </Button>
          ) : null}
        </>
      }
    >
      {fault.isPending ? <Skeleton lines={5} label="Arıza yükleniyor" /> : null}
      {fault.isError ? (
        <ErrorState onRetry={() => void fault.refetch()}>
          {fault.error instanceof ApiError ? fault.error.message : undefined}
        </ErrorState>
      ) : null}
      {fault.data ? (
        <div className={styles.form}>
          {failure ? (
            <InlineAlert tone="danger" title="Durum değiştirilemedi. " rule={failure.rule}>
              {failure.message}
            </InlineAlert>
          ) : null}
          {/* UI-6 / F6: the status order with the current step highlighted. */}
          <StatusOrder status={fault.data.status} />
          <FaultFacts fault={fault.data} />
          {canMove ? (
            <Field label="Not" hint="İsteğe bağlı; denetim kaydına yazılır.">
              <Textarea rows={2} value={note} onChange={(event) => setNote(event.target.value)} />
            </Field>
          ) : null}
          {scrapFailure ? (
            <InlineAlert
              tone="danger"
              title="Hurda talebi oluşturulamadı."
              rule={scrapFailure.rule}
            >
              {scrapFailure.message}
            </InlineAlert>
          ) : null}
          {hasRole('TEKNIK_PERSONEL') &&
          fault.data.target === 'EKIPMAN' &&
          fault.data.status !== 'COZULDU' &&
          fault.data.status !== 'HURDA' ? (
            <>
              <NumberField
                label="Hurda miktarı"
                ariaLabel="Hurda miktarı"
                value={scrapQuantity}
                onChange={setScrapQuantity}
                min={1}
                max={fault.data.affected_qty ?? undefined}
              />
              <Field label="Hurda gerekçesi">
                <Textarea
                  value={scrapReason}
                  onChange={(event) => setScrapReason(event.target.value)}
                />
              </Field>
            </>
          ) : null}
          {/* UI-6 / F2: the scrap request history, for every role. */}
          <ScrapHistory fault={fault.data} />
        </div>
      ) : null}
    </Modal>
  )
}

/** UI-6 / F6: "Durum sırası: Açık → İncelemede → Onarımda → Çözüldü", the current step marked. */
function StatusOrder({ status }: { status: string }) {
  const currentIndex = STATUS_ORDER.findIndex((step) => step.status === status)
  return (
    <p className={styles.statusOrder} aria-label="Durum sırası">
      <span className={styles.statusOrderLabel}>Durum sırası:</span>
      {STATUS_ORDER.map((step, index) => {
        const isCurrent = step.status === status
        const isDone = currentIndex >= 0 && index < currentIndex
        return (
          <span
            key={step.status}
            className={[
              styles.statusOrderStep,
              isCurrent ? styles.statusOrderCurrent : '',
              isDone ? styles.statusOrderDone : '',
            ]
              .filter(Boolean)
              .join(' ')}
            aria-current={isCurrent ? 'step' : undefined}
          >
            {step.label}
            {index < STATUS_ORDER.length - 1 ? ' →' : ''}
          </span>
        )
      })}
    </p>
  )
}

/** UI-6 / F2: the scrap requests of the fault with their decision. */
function ScrapHistory({ fault }: { fault: Fault }) {
  const requests = fault.scrap_requests ?? []
  if (requests.length === 0) return null
  return (
    <div className={styles.scrapHistory} aria-label="Hurda talebi geçmişi">
      <h3 className={styles.scrapHistoryTitle}>Hurda talebi geçmişi</h3>
      <ul className={styles.scrapHistoryList}>
        {requests.map((request) => {
          const status = SCRAP_STATUS_LABELS[request.status] ?? {
            label: request.status,
            tone: 'neutral' as const,
          }
          return (
            <li key={request.request_id} className={styles.scrapHistoryItem}>
              <span className={styles.scrapHistoryQty}>{formatNumber(request.quantity)} adet</span>
              <Badge tone={status.tone}>{status.label}</Badge>
              <span className={styles.scrapHistoryReason}>{request.reason}</span>
              <span className={styles.scrapHistoryMeta}>
                {request.requested_by_name ?? '—'} · {formatDateTime(request.requested_at)}
              </span>
              {request.decided_at ? (
                <span className={styles.scrapHistoryMeta}>
                  Karar: {request.decided_by_name ?? '—'} · {formatDateTime(request.decided_at)}
                </span>
              ) : null}
              {request.decision_note ? (
                <span className={styles.scrapHistoryMeta}>Not: {request.decision_note}</span>
              ) : null}
            </li>
          )
        })}
      </ul>
    </div>
  )
}

function FaultFacts({ fault }: { fault: Fault }) {
  return (
    <dl className={styles.kv}>
      <div>
        <dt>{fault.target === 'SAHA' ? 'Saha' : 'Ekipman'}</dt>
        <dd>{faultTargetName(fault)}</dd>
      </div>
      <div>
        <dt>Durum</dt>
        <dd>
          <Badge tone={faultStatusTone[fault.status]}>{faultStatusLabel[fault.status]}</Badge>
        </dd>
      </div>
      <div>
        <dt>Öncelik</dt>
        <dd>
          <Badge tone={faultSeverityTone[fault.severity]}>
            {faultSeverityLabel[fault.severity]}
          </Badge>
        </dd>
      </div>
      {fault.affected_qty != null ? (
        <div>
          <dt>Etkilenen miktar</dt>
          <dd>{formatNumber(fault.affected_qty)}</dd>
        </div>
      ) : null}
      {fault.room_fault_degree ? (
        <div>
          <dt>Arıza derecesi</dt>
          <dd>{roomFaultDegreeLabel[fault.room_fault_degree]}</dd>
        </div>
      ) : null}
      <div className={styles.wide}>
        <dt>Açıklama</dt>
        <dd>{fault.description}</dd>
      </div>
      <div>
        <dt>Bildiren</dt>
        <dd>{fault.reported_by_name}</dd>
      </div>
      <div>
        <dt>Bildirim zamanı</dt>
        <dd>{formatDateTime(fault.reported_at)}</dd>
      </div>
      {fault.resolved_at ? (
        <div>
          <dt>Çözüldüğü zaman</dt>
          <dd>{formatDateTime(fault.resolved_at)}</dd>
        </div>
      ) : null}
      {fault.resolution_note ? (
        <div className={styles.wide}>
          <dt>Çözüm notu</dt>
          <dd>{fault.resolution_note}</dd>
        </div>
      ) : null}
    </dl>
  )
}
