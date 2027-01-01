/**
 * "Bakım Kaydı Ekle" modal (FR-29, FR-32, BR-13) — SRS §8.3. Teknik Personel only.
 * Owner: Hilana (hilananassar) — [F3] #19.
 *
 * The record belongs to a facility (fields and other facilities) or to one serial-numbered unit
 * (FR-32), never both; the date cannot be in the future. Linked to a plan, saving moves the plan's
 * next date and the toast says it ("Sonraki bakım: 15.11.2026").
 * Opened from Saha Detay the facility is fixed; opened from a plan row the plan is preselected.
 */
import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useId, useState } from 'react'
import { useForm, useWatch, Controller } from 'react-hook-form'
import { ApiError } from '../../shared/api/client'
import { formatDate } from '../../shared/format'
import { maintenanceTypeLabel } from '../../shared/labels/tr'
import { Button } from '../../shared/ui/Button'
import { DateInput, Field, Input, Select, Textarea } from '../../shared/ui/Field'
import { NumberField } from '../../shared/ui/NumberField'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { useToast } from '../../shared/ui/toast-context'
import { facilitiesApi, facilityKeys } from '../facilities/api'
import type { AreaType } from '../facilities/area-types'
import {
  MAINTENANCE_TYPES,
  maintenanceApi,
  maintenanceKeys,
  maintenanceTypesFor,
  type MaintenancePlan,
  type RecordBody,
} from './api'
import {
  OTHER_TYPE,
  recordFormSchema,
  todayIso,
  type RecordFormInput,
  type RecordFormValues,
} from './record-schema'
import styles from './Maintenance.module.css'

const FACILITY_OPTIONS = { q: '', status: '', availableOnly: false, page: 1 } as const

/** Server field → form field, to show a 400 message next to the right control. */
const SERVER_FIELDS: Record<string, keyof RecordFormInput> = {
  facility_id: 'facility_id',
  equipment_id: 'equipment_id',
  plan_id: 'plan_id',
  maintenance_type: 'type_other',
  maintenance_date: 'maintenance_date',
  materials_used: 'materials_used',
  duration_min: 'duration_min',
  notes: 'notes',
}

export interface MaintenanceRecordModalProps {
  /** Opened from Saha Detay: the record is for this facility. */
  facility?: { facility_id: number; name: string; area_type?: AreaType }
  /** Opened from a plan row: the record belongs to this plan. */
  plan?: MaintenancePlan
  onClose: () => void
}

export function MaintenanceRecordModal({ facility, plan, onClose }: MaintenanceRecordModalProps) {
  const formId = useId()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [failure, setFailure] = useState<ApiError | null>(null)
  const fixedFacility =
    facility ?? (plan ? { facility_id: plan.facility_id, name: plan.facility_name } : undefined)

  const {
    register,
    control,
    handleSubmit,
    setError,
    setFocus,
    setValue,
    getValues,
    formState: { errors },
  } = useForm<RecordFormInput, unknown, RecordFormValues>({
    resolver: zodResolver(recordFormSchema),
    defaultValues: {
      target: 'facility',
      facility_id: fixedFacility ? String(fixedFacility.facility_id) : '',
      equipment_id: '',
      plan_id: plan ? String(plan.plan_id) : '',
      type_choice: plan ? plan.maintenance_type : '',
      type_other: '',
      maintenance_date: todayIso(),
      materials_used: '',
      duration_min: '',
      notes: '',
    },
  })
  const [target, facilityId, planId, typeChoice] = useWatch({
    control,
    name: ['target', 'facility_id', 'plan_id', 'type_choice'],
  })
  const selectedFacility = /^\d+$/.test(facilityId) ? Number(facilityId) : null

  const facilities = useQuery({
    queryKey: [...facilityKeys.list(FACILITY_OPTIONS), 'all'],
    queryFn: ({ signal }) => facilitiesApi.list(FACILITY_OPTIONS, signal, 100),
    enabled: !fixedFacility && target === 'facility',
  })
  const plans = useQuery({
    queryKey: maintenanceKeys.plans({
      facilityId: selectedFacility ?? '',
      maintenanceType: '',
      active: 'true',
      page: 1,
    }),
    queryFn: ({ signal }) =>
      maintenanceApi.listPlans(
        { facilityId: selectedFacility ?? '', maintenanceType: '', active: 'true', page: 1 },
        signal,
      ),
    enabled: target === 'facility' && selectedFacility !== null && !plan,
  })
  const units = useQuery({
    queryKey: maintenanceKeys.serialUnits,
    queryFn: ({ signal }) => maintenanceApi.serialUnits(signal),
    enabled: target === 'equipment',
    retry: false,
  })

  // P3-Hi2 (#131): only the types of the area's type (a plan row does not carry it, so it is read
  // from the facility). An older plan's own type stays selectable for that plan.
  const facilityDetail = useQuery({
    queryKey: facilityKeys.detail(plan?.facility_id ?? 0),
    queryFn: ({ signal }) => facilitiesApi.get(plan?.facility_id ?? 0, signal),
    enabled: plan !== undefined && facility?.area_type === undefined,
  })
  const areaType =
    facility?.area_type ??
    facilityDetail.data?.area_type ??
    facilities.data?.items.find((item) => item.facility_id === selectedFacility)?.area_type
  const planType =
    plan?.maintenance_type ??
    plans.data?.items.find((item) => String(item.plan_id) === planId)?.maintenance_type
  const types = target === 'equipment' ? MAINTENANCE_TYPES : maintenanceTypesFor(areaType, planType)
  const typesKey = types.join()
  useEffect(() => {
    const chosen = getValues('type_choice')
    if (chosen && chosen !== OTHER_TYPE && !typesKey.split(',').includes(chosen)) {
      setValue('type_choice', '')
    }
  }, [typesKey, getValues, setValue])

  // A plan brings its maintenance type; the user may still change it.
  useEffect(() => {
    const chosen = plans.data?.items.find((item) => String(item.plan_id) === planId)
    if (chosen && getValues('type_choice') === '') setValue('type_choice', chosen.maintenance_type)
  }, [planId, plans.data, getValues, setValue])

  const save = useMutation({
    mutationFn: (values: RecordFormValues) => {
      const body: RecordBody = {
        maintenance_type:
          values.type_choice === OTHER_TYPE ? values.type_other : values.type_choice,
        maintenance_date: values.maintenance_date,
      }
      if (values.target === 'facility') {
        body.facility_id = Number(values.facility_id)
        if (values.plan_id) body.plan_id = Number(values.plan_id)
      } else {
        body.equipment_id = Number(values.equipment_id)
      }
      if (values.materials_used) body.materials_used = values.materials_used
      if (values.duration_min) body.duration_min = Number(values.duration_min)
      if (values.notes) body.notes = values.notes
      return maintenanceApi.createRecord(body)
    },
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: maintenanceKeys.all })
      void queryClient.invalidateQueries({ queryKey: facilityKeys.all })
      toast.show(
        saved.plan
          ? `Bakım kaydedildi. Sonraki bakım: ${formatDate(saved.plan.next_date)}.`
          : 'Bakım kaydedildi.',
      )
      onClose()
    },
    onError: (error) => {
      const apiError =
        error instanceof ApiError
          ? error
          : new ApiError(0, { code: 'UNKNOWN', message: 'Beklenmeyen bir hata oluştu.' })
      const invalid = Object.entries(apiError.fieldErrors)
        .filter(([name]) => SERVER_FIELDS[name])
        .map(([name, message]) => [SERVER_FIELDS[name], message] as const)
      if (invalid.length > 0) {
        for (const [name, message] of invalid) setError(name, { message })
        setFocus(invalid[0][0])
        return
      }
      setFailure(apiError)
    },
  })

  return (
    <Modal
      open
      onClose={save.isPending ? () => undefined : onClose}
      title="Bakım Kaydı Ekle"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={save.isPending}>
            Vazgeç
          </Button>
          <Button type="submit" form={formId} busy={save.isPending} busyText="Kaydediliyor…">
            Kaydı Ekle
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
          <InlineAlert tone="danger" title="Bakım kaydedilemedi. " rule={failure.rule}>
            {failure.message}
          </InlineAlert>
        ) : null}

        {fixedFacility ? (
          <p className={styles.current}>
            Saha: <b>{fixedFacility.name}</b>
            {plan ? (
              <>
                {' '}
                — plan: <b>{maintenanceTypeLabel[plan.maintenance_type]}</b>
              </>
            ) : null}
          </p>
        ) : (
          <>
            <Field
              label="Kayıt hedefi"
              hint="Saha dışındaki tesisler ve seri numaralı ekipmanlar da seçilebilir (FR-32)."
            >
              <Select {...register('target')}>
                <option value="facility">Saha / tesis</option>
                <option value="equipment">Seri numaralı ekipman</option>
              </Select>
            </Field>

            {target === 'facility' ? (
              <Field label="Saha" error={errors.facility_id?.message}>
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
            ) : (
              <Field
                label="Ekipman"
                error={
                  errors.equipment_id?.message ??
                  (units.isError ? 'Ekipman listesi şu anda alınamıyor.' : undefined)
                }
                hint="Yalnız seri numaralı ekipmanlar listelenir."
              >
                <Select {...register('equipment_id')} disabled={!units.isSuccess}>
                  <option value="">{units.isPending ? 'Yükleniyor…' : 'Ekipman seçin'}</option>
                  {units.data?.items.map((unit) => (
                    <option key={unit.equipment_id} value={unit.equipment_id}>
                      {unit.serial_no ? `${unit.name} (${unit.serial_no})` : unit.name}
                    </option>
                  ))}
                </Select>
              </Field>
            )}
          </>
        )}

        {target === 'facility' && !plan && selectedFacility !== null ? (
          <Field
            label="Bakım planı"
            error={errors.plan_id?.message}
            hint="İsteğe bağlı. Plana bağlı kayıt planın sonraki bakım tarihini günceller."
          >
            <Select {...register('plan_id')}>
              <option value="">Plana bağlı değil</option>
              {plans.data?.items.map((item) => (
                <option key={item.plan_id} value={item.plan_id}>
                  {maintenanceTypeLabel[item.maintenance_type]} — sonraki{' '}
                  {formatDate(item.next_date)}
                </option>
              ))}
            </Select>
          </Field>
        ) : null}

        <Field label="İşlem" error={errors.type_choice?.message}>
          <Select {...register('type_choice')}>
            <option value="">İşlem seçin</option>
            {types.map((type) => (
              <option key={type} value={type}>
                {maintenanceTypeLabel[type]}
              </option>
            ))}
            <option value={OTHER_TYPE}>Diğer (onarım vb.)</option>
          </Select>
        </Field>

        {typeChoice === OTHER_TYPE ? (
          <Field label="İşlem adı" error={errors.type_other?.message} hint="Örneğin Onarım.">
            <Input autoComplete="off" {...register('type_other')} />
          </Field>
        ) : null}

        <Field
          label="Bakım tarihi"
          error={errors.maintenance_date?.message}
          hint="Gelecek bir tarih girilemez."
        >
          <DateInput max={todayIso()} {...register('maintenance_date')} />
        </Field>

        <Field
          label="Kullanılan malzeme"
          error={errors.materials_used?.message}
          hint="İsteğe bağlı."
        >
          <Input autoComplete="off" {...register('materials_used')} />
        </Field>

        {/* UI-6 / F1: the shared quantity input. */}
        <Controller
          control={control}
          name="duration_min"
          render={({ field }) => (
            <NumberField
              label="Süre (dakika)"
              ariaLabel="Süre (dakika)"
              value={field.value}
              onChange={field.onChange}
              error={errors.duration_min?.message}
              hint="İsteğe bağlı."
              min={0}
              clampOnBlur={false}
            />
          )}
        />

        <Field label="Notlar" error={errors.notes?.message} hint="İsteğe bağlı.">
          <Textarea rows={3} {...register('notes')} />
        </Field>
      </form>
    </Modal>
  )
}
