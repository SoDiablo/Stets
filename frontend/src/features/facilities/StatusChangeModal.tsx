/**
 * "Durumu Değiştir" modal (FR-25): new status + mandatory reason. Yönetici and Teknik Personel.
 * Owner: Hilana (hilananassar) — [F1] #17.
 *
 * A BAKIMDA or ARIZALI facility cannot be opened while its maintenance or fault is not closed
 * (BR-12, team policy D-13); the server answers 409 and the message appears at the top of the form.
 */
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { useForm } from 'react-hook-form'
import { ApiError } from '../../shared/api/client'
import { facilityStatusLabel } from '../../shared/labels/tr'
import { Button } from '../../shared/ui/Button'
import { Field, Select, Textarea } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { useToast } from '../../shared/ui/toast-context'
import {
  FACILITY_STATUSES,
  facilitiesApi,
  facilityKeys,
  type Facility,
  type FacilityStatus,
} from './api'
import {
  statusChangeSchema,
  type StatusChangeInput,
  type StatusChangeValues,
} from './facility-schema'
import styles from './Facilities.module.css'

const FORM_FIELDS = ['status', 'reason'] as const

export interface StatusChangeModalProps {
  facility: Pick<Facility, 'facility_id' | 'name' | 'status'>
  onClose: () => void
}

export function StatusChangeModal({ facility, onClose }: StatusChangeModalProps) {
  const formId = useId()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [failure, setFailure] = useState<ApiError | null>(null)

  const {
    register,
    handleSubmit,
    setError,
    setFocus,
    formState: { errors },
  } = useForm<StatusChangeInput, unknown, StatusChangeValues>({
    resolver: zodResolver(statusChangeSchema),
    defaultValues: { status: '', reason: '' },
  })

  const save = useMutation({
    mutationFn: ({ status, reason }: StatusChangeValues) =>
      facilitiesApi.changeStatus(facility.facility_id, {
        status: status as FacilityStatus,
        reason,
      }),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: facilityKeys.all })
      toast.show(`${saved.name} durumu değiştirildi: ${facilityStatusLabel[saved.status]}.`)
      onClose()
    },
    onError: (error) => {
      const apiError =
        error instanceof ApiError
          ? error
          : new ApiError(0, { code: 'UNKNOWN', message: 'Beklenmeyen bir hata oluştu.' })
      const fieldErrors = apiError.fieldErrors
      const invalid = FORM_FIELDS.filter((name) => fieldErrors[name])
      if (invalid.length > 0) {
        for (const name of invalid) setError(name, { message: fieldErrors[name] })
        setFocus(invalid[0])
        return
      }
      setFailure(apiError)
    },
  })

  return (
    <Modal
      open
      onClose={save.isPending ? () => undefined : onClose}
      title="Durumu Değiştir"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={save.isPending}>
            Vazgeç
          </Button>
          <Button type="submit" form={formId} busy={save.isPending} busyText="Kaydediliyor…">
            Durumu Değiştir
          </Button>
        </>
      }
    >
      <form
        id={formId}
        className={styles.form}
        noValidate
        onSubmit={handleSubmit((values) => {
          setFailure(null)
          save.mutate(values)
        })}
      >
        {failure ? (
          <InlineAlert tone="danger" title="Durum değiştirilemedi. " rule={failure.rule}>
            {failure.message}
          </InlineAlert>
        ) : null}

        <p className={styles.current}>
          {facility.name} — şu anki durum: <b>{facilityStatusLabel[facility.status]}</b>
        </p>

        <Field label="Yeni durum" error={errors.status?.message}>
          <Select {...register('status')}>
            <option value="">Durum seçin</option>
            {FACILITY_STATUSES.filter((status) => status !== facility.status).map((status) => (
              <option key={status} value={status}>
                {facilityStatusLabel[status]}
              </option>
            ))}
          </Select>
        </Field>

        <Field
          label="Gerekçe"
          error={errors.reason?.message}
          hint="Durum geçmişinde bu gerekçe ile görünür."
        >
          <Textarea rows={3} {...register('reason')} />
        </Field>
      </form>
    </Modal>
  )
}
