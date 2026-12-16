/**
 * "Yeni Saha" and "Sahayı Düzenle" form in a modal (FR-23). Yönetici only (BR-17).
 * Owner: Hilana (hilananassar) — [F1] #17.
 *
 * Render it only while open, with a `key` per facility, so every opening starts from fresh values.
 * The status is not part of this form: it changes only with a reason (Durumu Değiştir, FR-25).
 */
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { useForm, Controller } from 'react-hook-form'
import { ApiError } from '../../shared/api/client'
import { Button } from '../../shared/ui/Button'
import { Field, Input } from '../../shared/ui/Field'
import { NumberField } from '../../shared/ui/NumberField'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { useToast } from '../../shared/ui/toast-context'
import { facilitiesApi, facilityKeys, type Facility } from './api'
import {
  facilityFormSchema,
  type FacilityFormInput,
  type FacilityFormValues,
} from './facility-schema'
import styles from './Facilities.module.css'

const FORM_FIELDS = ['name', 'facility_type', 'surface_type', 'location', 'capacity'] as const

export interface FacilityFormModalProps {
  /** The facility being edited; omitted for a new one. */
  facility?: Facility
  onClose: () => void
}

export function FacilityFormModal({ facility, onClose }: FacilityFormModalProps) {
  const formId = useId()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [failure, setFailure] = useState<ApiError | null>(null)
  const editing = facility !== undefined

  const {
    register,
    control,
    handleSubmit,
    setError,
    setFocus,
    formState: { errors },
  } = useForm<FacilityFormInput, unknown, FacilityFormValues>({
    resolver: zodResolver(facilityFormSchema),
    defaultValues: {
      name: facility?.name ?? '',
      facility_type: facility?.facility_type ?? '',
      surface_type: facility?.surface_type ?? '',
      location: facility?.location ?? '',
      capacity: facility?.capacity != null ? String(facility.capacity) : '',
    },
  })

  const save = useMutation({
    mutationFn: (values: FacilityFormValues) =>
      facility ? facilitiesApi.update(facility.facility_id, values) : facilitiesApi.create(values),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: facilityKeys.all })
      toast.show(
        editing ? `Değişiklikler kaydedildi: ${saved.name}.` : `Saha eklendi: ${saved.name}.`,
      )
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
      title={editing ? 'Sahayı Düzenle' : 'Yeni Saha'}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={save.isPending}>
            Vazgeç
          </Button>
          <Button type="submit" form={formId} busy={save.isPending} busyText="Kaydediliyor…">
            {editing ? 'Değişiklikleri Kaydet' : 'Sahayı Ekle'}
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
          <InlineAlert
            tone="danger"
            title={editing ? 'Değişiklik kaydedilemedi. ' : 'Saha eklenemedi. '}
            rule={failure.rule}
          >
            {failure.message}
          </InlineAlert>
        ) : null}

        <Field label="Saha adı" error={errors.name?.message}>
          <Input autoComplete="off" {...register('name')} />
        </Field>

        <Field
          label="Saha türü"
          error={errors.facility_type?.message}
          hint="Örneğin Futbol Sahası, Kapalı Salon, Tenis Kortu."
        >
          <Input autoComplete="off" {...register('facility_type')} />
        </Field>

        <Field label="Zemin tipi" error={errors.surface_type?.message} hint="İsteğe bağlı.">
          <Input autoComplete="off" {...register('surface_type')} />
        </Field>

        <Field label="Konum" error={errors.location?.message} hint="İsteğe bağlı.">
          <Input autoComplete="off" {...register('location')} />
        </Field>

        {/* UI-6 / F1: the shared quantity input. */}
        <Controller
          control={control}
          name="capacity"
          render={({ field }) => (
            <NumberField
              label="Kapasite (kişi)"
              ariaLabel="Kapasite (kişi)"
              value={field.value}
              onChange={field.onChange}
              error={errors.capacity?.message}
              hint="İsteğe bağlı; girilirse 0'dan büyük olmalıdır."
              min={0}
              clampOnBlur={false}
            />
          )}
        />
      </form>
    </Modal>
  )
}
