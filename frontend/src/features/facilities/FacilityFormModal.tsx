/**
 * "Yeni Saha" and "Sahayı Düzenle" form in a modal (FR-23). Yönetici only (BR-17).
 * Owner: Hilana (hilananassar) — [F1] #17.
 *
 * Render it only while open, with a `key` per facility, so every opening starts from fresh values.
 * The status is not part of this form: it changes only with a reason (Durumu Değiştir, FR-25).
 * P3-Hi1 (#130): area type, the sport area a support area belongs to, and QR/turnike etkin.
 */
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { useForm, useWatch, Controller } from 'react-hook-form'
import { ApiError } from '../../shared/api/client'
import { Button } from '../../shared/ui/Button'
import { Checkbox, Field, Input, Select } from '../../shared/ui/Field'
import { NumberField } from '../../shared/ui/NumberField'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { useToast } from '../../shared/ui/toast-context'
import { facilitiesApi, facilityKeys, type Facility, type FacilityFilters } from './api'
import { SPORT_AREA_TYPES, SUPPORT_AREA_TYPES, areaTypeLabel, isSupportArea } from './area-types'
import {
  DEFAULT_HOURS,
  facilityFormSchema,
  type FacilityFormInput,
  type FacilityFormValues,
} from './facility-schema'
import styles from './Facilities.module.css'

const FORM_FIELDS = [
  'name',
  'facility_type',
  'area_type',
  'parent_facility_id',
  'qr_enabled',
  'surface_type',
  'location',
  'capacity',
  'opens_at',
  'closes_at',
] as const

/** Sport areas a support area can be linked to (at most 100 — P-06). */
const SPORT_AREAS: FacilityFilters = {
  q: '',
  status: '',
  availableOnly: false,
  page: 1,
  areaGroup: 'SPOR',
}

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
      area_type: facility?.area_type ?? '',
      parent_facility_id:
        facility?.parent_facility_id != null ? String(facility.parent_facility_id) : '',
      qr_enabled: facility?.qr_enabled ?? false,
      surface_type: facility?.surface_type ?? '',
      location: facility?.location ?? '',
      capacity: facility?.capacity != null ? String(facility.capacity) : '',
      opens_at: (facility?.opens_at ?? DEFAULT_HOURS.opens_at).slice(0, 5),
      closes_at: (facility?.closes_at ?? DEFAULT_HOURS.closes_at).slice(0, 5),
    },
  })

  const areaType = useWatch({ control, name: 'area_type' })
  const support = isSupportArea(areaType)
  const sportAreas = useQuery({
    queryKey: facilityKeys.list(SPORT_AREAS),
    queryFn: ({ signal }) => facilitiesApi.list(SPORT_AREAS, signal, 100),
    enabled: support,
  })
  // An area cannot be linked to itself.
  const parentOptions = (sportAreas.data?.items ?? []).filter(
    (option) => option.facility_id !== facility?.facility_id,
  )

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

        <Field label="Alan türü" error={errors.area_type?.message}>
          <Select {...register('area_type')}>
            <option value="">Alan türü seçin</option>
            <optgroup label="Spor alanları">
              {SPORT_AREA_TYPES.map((type) => (
                <option key={type} value={type}>
                  {areaTypeLabel[type]}
                </option>
              ))}
            </optgroup>
            <optgroup label="Destek alanları">
              {SUPPORT_AREA_TYPES.map((type) => (
                <option key={type} value={type}>
                  {areaTypeLabel[type]}
                </option>
              ))}
            </optgroup>
          </Select>
        </Field>

        {support ? (
          <Field
            label="Bağlı olduğu spor alanı"
            error={errors.parent_facility_id?.message}
            hint={
              sportAreas.isError
                ? 'Spor alanları yüklenemedi. Formu kapatıp tekrar açın.'
                : 'Soyunma odası, duş ve ortak alan yalnızca bir spor alanına bağlanır.'
            }
          >
            {/* Controlled: the saved sport area is selected once the options have loaded. */}
            <Controller
              control={control}
              name="parent_facility_id"
              render={({ field }) => (
                <Select
                  ref={field.ref}
                  name={field.name}
                  value={field.value}
                  onChange={field.onChange}
                  onBlur={field.onBlur}
                  disabled={sportAreas.isPending}
                >
                  <option value="">
                    {sportAreas.isPending ? 'Spor alanları yükleniyor…' : 'Spor alanı seçin'}
                  </option>
                  {parentOptions.map((option) => (
                    <option key={option.facility_id} value={String(option.facility_id)}>
                      {option.name} ({areaTypeLabel[option.area_type]})
                    </option>
                  ))}
                </Select>
              )}
            />
          </Field>
        ) : null}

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

        <Field label="Açılış saati" error={errors.opens_at?.message}>
          <Input type="time" {...register('opens_at')} />
        </Field>
        <Field
          label="Kapanış saati"
          error={errors.closes_at?.message}
          hint="İsteğe bağlı; boş bırakılırsa 08:00–23:00 kullanılır."
        >
          <Input type="time" {...register('closes_at')} />
        </Field>
        {support ? null : <Checkbox label="QR/turnike etkin" {...register('qr_enabled')} />}
      </form>
    </Modal>
  )
}
