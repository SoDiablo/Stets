/**
 * "Periyodu Değiştir" modal (FR-28): a new period recalculates the next date from the last date.
 * Teknik Personel only. Owner: Hilana (hilananassar) — [F2] #18.
 */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useId, useState, type FormEvent } from 'react'
import { ApiError } from '../../shared/api/client'
import { formatDate } from '../../shared/format'
import { maintenanceTypeLabel } from '../../shared/labels/tr'
import { Button } from '../../shared/ui/Button'
import { Field, Input } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { useToast } from '../../shared/ui/toast-context'
import { facilityKeys } from '../facilities/api'
import { maintenanceApi, maintenanceKeys, type MaintenancePlan } from './api'
import { addDays } from './plan-schema'
import styles from './Maintenance.module.css'

export interface PlanPeriodModalProps {
  plan: MaintenancePlan
  onClose: () => void
}

export function PlanPeriodModal({ plan, onClose }: PlanPeriodModalProps) {
  const formId = useId()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [value, setValue] = useState(String(plan.period_days))
  const [error, setError] = useState<string | undefined>()
  const [failure, setFailure] = useState<ApiError | null>(null)

  const period = /^\d+$/.test(value.trim()) ? Number(value) : NaN
  const valid = period >= 1 && period <= 365
  const preview = valid && plan.last_date ? addDays(plan.last_date, period) : plan.next_date

  const save = useMutation({
    mutationFn: (period_days: number) => maintenanceApi.updatePlan(plan.plan_id, { period_days }),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: maintenanceKeys.all })
      void queryClient.invalidateQueries({ queryKey: facilityKeys.all })
      toast.show(
        `Periyot ${saved.period_days} gün olarak kaydedildi. Sonraki bakım: ${formatDate(saved.next_date)}.`,
      )
      onClose()
    },
    onError: (cause) => {
      const apiError =
        cause instanceof ApiError
          ? cause
          : new ApiError(0, { code: 'UNKNOWN', message: 'Beklenmeyen bir hata oluştu.' })
      if (apiError.fieldErrors.period_days) setError(apiError.fieldErrors.period_days)
      else setFailure(apiError)
    },
  })

  const submit = (event: FormEvent) => {
    event.preventDefault()
    setFailure(null)
    if (!valid) {
      setError('Periyot 1 ile 365 gün arasında olmalıdır.')
      return
    }
    setError(undefined)
    save.mutate(period)
  }

  return (
    <Modal
      open
      onClose={save.isPending ? () => undefined : onClose}
      title="Periyodu Değiştir"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={save.isPending}>
            Vazgeç
          </Button>
          <Button type="submit" form={formId} busy={save.isPending} busyText="Kaydediliyor…">
            Kaydet
          </Button>
        </>
      }
    >
      <form id={formId} className={styles.form} noValidate onSubmit={submit}>
        {failure ? (
          <InlineAlert tone="danger" title="Periyot değiştirilemedi. " rule={failure.rule}>
            {failure.message}
          </InlineAlert>
        ) : null}
        <p className={styles.current}>
          {plan.facility_name} — <b>{maintenanceTypeLabel[plan.maintenance_type]}</b>
        </p>
        <Field label="Periyot (gün)" error={error} hint="1 ile 365 gün arasında.">
          <Input
            inputMode="numeric"
            autoComplete="off"
            value={value}
            onChange={(event) => setValue(event.target.value)}
          />
        </Field>
        <p className={styles.calculated} aria-live="polite">
          Sonraki bakım: <b>{formatDate(preview)}</b>
          {plan.last_date ? null : ' (ilk planlı tarih; son bakım kaydı yok)'}
        </p>
      </form>
    </Modal>
  )
}
