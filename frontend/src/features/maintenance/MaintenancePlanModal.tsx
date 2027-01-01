/**
 * "Bakım Planı Ekle" modal (FR-27, FR-28, BR-11). Teknik Personel only.
 * Owner: Hilana (hilananassar) — [F2] #18.
 *
 * With a last maintenance date the next date is calculated and shown (last + period); without one
 * the user enters the first planned date. Opened from Saha Detay the facility is fixed.
 * Render it only while open, so every opening starts from empty values.
 */
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useId, useState } from 'react'
import { useForm, useWatch, Controller } from 'react-hook-form'
import { ApiError } from '../../shared/api/client'
import { formatDate } from '../../shared/format'
import { maintenanceTypeLabel } from '../../shared/labels/tr'
import { Button } from '../../shared/ui/Button'
import { DateInput, Field, Select } from '../../shared/ui/Field'
import { NumberField } from '../../shared/ui/NumberField'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { useToast } from '../../shared/ui/toast-context'
import { facilitiesApi, facilityKeys } from '../facilities/api'
import type { AreaType } from '../facilities/area-types'
import { maintenanceApi, maintenanceKeys, maintenanceTypesFor, type PlanBody } from './api'
import { addDays, planFormSchema, type PlanFormInput, type PlanFormValues } from './plan-schema'
import styles from './Maintenance.module.css'

const FORM_FIELDS = [
  'facility_id',
  'maintenance_type',
  'period_days',
  'last_date',
  'next_date',
] as const

/** All facilities for the select (the API allows at most 100 per page). */
const FACILITY_OPTIONS = { q: '', status: '', availableOnly: false, page: 1 } as const

export interface MaintenancePlanModalProps {
  /** Opened from Saha Detay: the plan is for this facility. */
  facility?: { facility_id: number; name: string; area_type?: AreaType }
  onClose: () => void
}

export function MaintenancePlanModal({ facility, onClose }: MaintenancePlanModalProps) {
  const formId = useId()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [failure, setFailure] = useState<ApiError | null>(null)

  const facilities = useQuery({
    queryKey: [...facilityKeys.list(FACILITY_OPTIONS), 'all'],
    queryFn: ({ signal }) => facilitiesApi.list(FACILITY_OPTIONS, signal, 100),
    enabled: facility === undefined,
  })

  const {
    register,
    control,
    handleSubmit,
    setError,
    setFocus,
    setValue,
    getValues,
    formState: { errors },
  } = useForm<PlanFormInput, unknown, PlanFormValues>({
    resolver: zodResolver(planFormSchema),
    defaultValues: {
      facility_id: facility ? String(facility.facility_id) : '',
      maintenance_type: '',
      period_days: '',
      last_date: '',
      next_date: '',
    },
  })
  const [lastDate, period, facilityId] = useWatch({
    control,
    name: ['last_date', 'period_days', 'facility_id'],
  })
  // P3-Hi2 (#131): only the maintenance types of the chosen area's type.
  const areaType =
    facility?.area_type ??
    facilities.data?.items.find((item) => String(item.facility_id) === facilityId)?.area_type
  const types = maintenanceTypesFor(areaType)
  const typesKey = types.join()
  useEffect(() => {
    const chosen = getValues('maintenance_type')
    if (chosen && !typesKey.split(',').includes(chosen)) setValue('maintenance_type', '')
  }, [typesKey, getValues, setValue])
  const periodDays = /^\d+$/.test(period.trim()) ? Number(period) : NaN
  const calculated =
    lastDate && periodDays >= 1 && periodDays <= 365 ? addDays(lastDate, periodDays) : null

  const save = useMutation({
    mutationFn: (values: PlanFormValues) => {
      const body: PlanBody = {
        facility_id: values.facility_id,
        maintenance_type: values.maintenance_type,
        period_days: values.period_days,
        ...(values.last_date ? { last_date: values.last_date } : { next_date: values.next_date }),
      }
      return maintenanceApi.createPlan(body)
    },
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: maintenanceKeys.all })
      void queryClient.invalidateQueries({ queryKey: facilityKeys.all })
      toast.show(
        `Bakım planı eklendi: ${saved.facility_name}, ${maintenanceTypeLabel[saved.maintenance_type]}. ` +
          `Sonraki bakım: ${formatDate(saved.next_date)}.`,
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
      title="Bakım Planı Ekle"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={save.isPending}>
            Vazgeç
          </Button>
          <Button type="submit" form={formId} busy={save.isPending} busyText="Kaydediliyor…">
            Planı Ekle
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
          <InlineAlert tone="danger" title="Plan eklenemedi. " rule={failure.rule}>
            {failure.message}
          </InlineAlert>
        ) : null}

        {facility ? (
          <p className={styles.current}>
            Saha: <b>{facility.name}</b>
          </p>
        ) : (
          <Field
            label="Saha"
            error={
              errors.facility_id?.message ??
              (facilities.isError ? 'Sahalar yüklenemedi.' : undefined)
            }
          >
            <Select {...register('facility_id')} disabled={facilities.isPending}>
              <option value="">
                {facilities.isPending ? 'Sahalar yükleniyor…' : 'Saha seçin'}
              </option>
              {facilities.data?.items.map((item) => (
                <option key={item.facility_id} value={item.facility_id}>
                  {item.name}
                </option>
              ))}
            </Select>
          </Field>
        )}

        <Field label="Bakım türü" error={errors.maintenance_type?.message}>
          <Select {...register('maintenance_type')} disabled={types.length === 0}>
            <option value="">{types.length === 0 ? 'Önce saha seçin' : 'Bakım türü seçin'}</option>
            {types.map((type) => (
              <option key={type} value={type}>
                {maintenanceTypeLabel[type]}
              </option>
            ))}
          </Select>
        </Field>

        {/* UI-6 / F1: the shared quantity input. */}
        <Controller
          control={control}
          name="period_days"
          render={({ field }) => (
            <NumberField
              label="Periyot (gün)"
              ariaLabel="Periyot (gün)"
              value={field.value}
              onChange={field.onChange}
              error={errors.period_days?.message}
              hint="1 ile 365 gün arasında."
              min={1}
              max={365}
              clampOnBlur={false}
            />
          )}
        />

        <Field
          label="Son bakım tarihi"
          error={errors.last_date?.message}
          hint="İsteğe bağlı. Girilirse sonraki bakım tarihi hesaplanır."
        >
          <DateInput {...register('last_date')} />
        </Field>

        {lastDate ? (
          <p className={styles.calculated} aria-live="polite">
            Sonraki bakım:{' '}
            <b>{calculated ? formatDate(calculated) : 'periyot girildiğinde hesaplanır'}</b>
          </p>
        ) : (
          <Field
            label="İlk planlı bakım tarihi"
            error={errors.next_date?.message}
            hint="Son bakım tarihi yoksa zorunludur."
          >
            <DateInput {...register('next_date')} />
          </Field>
        )}
      </form>
    </Modal>
  )
}
