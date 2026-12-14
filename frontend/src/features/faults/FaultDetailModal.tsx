/**
 * Fault detail with the next status step (FR-34). Owner: Hilana (hilananassar) — [F5] #21.
 *
 * Only Teknik Personel moves a fault, one step at a time: İncelemeye Al → Onarıma Al →
 * Çözüldü Olarak Kapat. Çözüldü and Hurda are final. Other roles see the detail only.
 * [F6] #22: closing an equipment fault returns its units to usable stock (the toast says so).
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
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { ErrorState, Skeleton } from '../../shared/ui/States'
import { useToast } from '../../shared/ui/toast-context'
import { facilityKeys } from '../facilities/api'
import { NEXT_STEP, faultKeys, faultTargetName, faultsApi, type Fault } from './api'
import styles from './Faults.module.css'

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
  const [scrapQuantity, setScrapQuantity] = useState(1)
  const [failure, setFailure] = useState<ApiError | null>(null)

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
    mutationFn: () => faultsApi.requestScrap(faultId, scrapQuantity, scrapReason.trim()),
    onSuccess: () => {
      toast.show('Hurda talebi oluşturuldu.')
      setScrapReason('')
      void queryClient.invalidateQueries({ queryKey: faultKeys.all })
    },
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
          fault.data.status !== 'HURDA' ? (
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
          <FaultFacts fault={fault.data} />
          {canMove ? (
            <Field label="Not" hint="İsteğe bağlı; denetim kaydına yazılır.">
              <Textarea rows={2} value={note} onChange={(event) => setNote(event.target.value)} />
            </Field>
          ) : null}
          {hasRole('TEKNIK_PERSONEL') &&
          fault.data.target === 'EKIPMAN' &&
          fault.data.status !== 'COZULDU' &&
          fault.data.status !== 'HURDA' ? (
            <>
              <Field label="Hurda miktarı">
                <input
                  type="number"
                  min={1}
                  max={fault.data.affected_qty ?? 1}
                  value={scrapQuantity}
                  onChange={(event) => setScrapQuantity(Number(event.target.value))}
                />
              </Field>
              <Field label="Hurda gerekçesi">
                <Textarea
                  value={scrapReason}
                  onChange={(event) => setScrapReason(event.target.value)}
                />
              </Field>
            </>
          ) : null}
        </div>
      ) : null}
    </Modal>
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
