/** Add or edit a plan card (#175). Type and duration are fixed once the plan exists; a new price
 * never changes subscriptions that were already sold (the server keeps their own list price). */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { ApiError } from '../../shared/api/client'
import { todayIso } from '../../shared/format'
import { subscriptionTypeLabel, type SubscriptionType } from '../../shared/labels/tr'
import { DateInput, Field, Input, Select, Textarea } from '../../shared/ui/Field'
import { useToast } from '../../shared/ui/toast-context'
import { AMOUNT_ERROR, amountText, parseAmount } from './money'
import {
  planKeys,
  plansApi,
  type AvailabilityKind,
  type DurationKind,
  type Plan,
  type PlanBody,
} from './plan-api'
import { FormDialog } from './PaymentDialogs'
import styles from './Subscriptions.module.css'

const AVAILABILITY: Record<AvailabilityKind, string> = {
  SURESIZ: 'Süresiz',
  BIR_AY: '1 ay (başlangıçtan itibaren)',
  TARIH_ARALIGI: 'Tarih aralığı',
}
const DURATION: Record<DurationKind, string> = {
  AYLIK: 'Aylık (bitiş tarihi otomatik)',
  SECILEN_TARIH: 'Tarih seçerek (fiyat güne göre hesaplanır)',
}

function initial(plan: Plan | null) {
  return {
    name: plan?.name ?? '',
    subscription_type: plan?.subscription_type ?? ('SINIRSIZ' as SubscriptionType),
    duration_kind: plan?.duration_kind ?? ('AYLIK' as DurationKind),
    package_hours: plan?.package_hours ? String(plan.package_hours) : '',
    price: plan ? amountText(plan.price) : '',
    description: plan?.description ?? '',
    availability_kind: plan?.availability_kind ?? ('SURESIZ' as AvailabilityKind),
    available_from: plan?.available_from ?? todayIso(),
    available_until: plan?.available_until ?? '',
  }
}
type Values = ReturnType<typeof initial>

function check(values: Values): Partial<Record<keyof Values, string>> {
  const errors: Partial<Record<keyof Values, string>> = {}
  if (!values.name.trim()) errors.name = 'Ad zorunludur.'
  if (!Number(parseAmount(values.price))) errors.price = AMOUNT_ERROR
  if (values.subscription_type === 'PAKET' && !/^[1-9]\d{0,4}$/.test(values.package_hours)) {
    errors.package_hours = 'Saat hakkı 1 veya daha büyük bir tam sayı olmalıdır.'
  }
  if (values.availability_kind !== 'SURESIZ' && !values.available_from) {
    errors.available_from = 'Başlangıç tarihi seçin.'
  }
  if (values.availability_kind === 'TARIH_ARALIGI') {
    if (!values.available_until) errors.available_until = 'Bitiş tarihi seçin.'
    else if (values.available_until < values.available_from) {
      errors.available_until = 'Bitiş tarihi başlangıçtan önce olamaz.'
    }
  }
  return errors
}

export function PlanFormModal({ plan, onClose }: { plan: Plan | null; onClose: () => void }) {
  const formId = useId()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [values, setValues] = useState(() => initial(plan))
  const [checked, setChecked] = useState(false)
  const set = (change: Partial<Values>) => setValues((current) => ({ ...current, ...change }))
  const save = useMutation({
    mutationFn: ({ subscription_type, duration_kind, ...body }: PlanBody) =>
      plan
        ? plansApi.update(plan.plan_id, body)
        : plansApi.create({ subscription_type, duration_kind, ...body }),
    onSuccess: (saved) => {
      toast.show(`Plan kaydedildi: ${saved.name}.`)
      onClose()
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: planKeys.all }),
  })
  const server = save.error instanceof ApiError ? save.error.fieldErrors : {}
  const errors = { ...server, ...(checked ? check(values) : {}) }
  return (
    <FormDialog
      title={plan ? 'Planı Düzenle' : 'Yeni Plan'}
      formId={formId}
      action="Planı Kaydet"
      saving={save.isPending}
      error={save.error}
      onClose={onClose}
      onSubmit={(event) => {
        event.preventDefault()
        setChecked(true)
        if (Object.keys(check(values)).length > 0) return
        const offered = values.availability_kind !== 'SURESIZ'
        save.mutate({
          ...values,
          name: values.name.trim(),
          description: values.description.trim() || null,
          price: parseAmount(values.price) as string,
          package_hours: values.subscription_type === 'PAKET' ? Number(values.package_hours) : null,
          available_from: offered ? values.available_from : null,
          available_until:
            values.availability_kind === 'TARIH_ARALIGI' ? values.available_until : null,
        })
      }}
    >
      <Field label="Plan adı" error={errors.name}>
        <Input
          autoComplete="off"
          maxLength={100}
          value={values.name}
          onChange={(event) => set({ name: event.target.value })}
        />
      </Field>
      {plan ? null : (
        <>
          <Field label="Abonelik türü" hint="Plan kaydedildikten sonra değişmez.">
            <Select
              value={values.subscription_type}
              onChange={(event) =>
                set({ subscription_type: event.target.value as SubscriptionType })
              }
            >
              {Object.entries(subscriptionTypeLabel).map(([code, label]) => (
                <option key={code} value={code}>
                  {label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Süre" hint="Plan kaydedildikten sonra değişmez.">
            <Select
              value={values.duration_kind}
              onChange={(event) => set({ duration_kind: event.target.value as DurationKind })}
            >
              {Object.entries(DURATION).map(([code, label]) => (
                <option key={code} value={code}>
                  {label}
                </option>
              ))}
            </Select>
          </Field>
        </>
      )}
      <div className={styles.pair}>
        <Field
          label={values.duration_kind === 'AYLIK' ? 'Fiyat (TL)' : 'Fiyat (TL / ay)'}
          error={errors.price}
        >
          <Input
            inputMode="decimal"
            autoComplete="off"
            placeholder="ör. 1.000"
            value={values.price}
            onChange={(event) => set({ price: event.target.value })}
          />
        </Field>
        {values.subscription_type === 'PAKET' ? (
          <Field label="Aylık saat hakkı" error={errors.package_hours}>
            <Input
              inputMode="numeric"
              autoComplete="off"
              value={values.package_hours}
              onChange={(event) => set({ package_hours: event.target.value })}
            />
          </Field>
        ) : null}
      </div>
      {plan ? (
        <p className={styles.muted}>Yeni fiyat yalnızca bundan sonraki dönemler için geçerlidir.</p>
      ) : null}
      <Field label="Açıklama (isteğe bağlı)" error={errors.description}>
        <Textarea
          rows={2}
          maxLength={500}
          value={values.description}
          onChange={(event) => set({ description: event.target.value })}
        />
      </Field>
      <Field label="Sunulma süresi" hint="Süre dışında kart, yeni abonelik formunda görünmez.">
        <Select
          value={values.availability_kind}
          onChange={(event) => set({ availability_kind: event.target.value as AvailabilityKind })}
        >
          {Object.entries(AVAILABILITY).map(([code, label]) => (
            <option key={code} value={code}>
              {label}
            </option>
          ))}
        </Select>
      </Field>
      {values.availability_kind === 'SURESIZ' ? null : (
        <div className={styles.pair}>
          <Field label="Sunulmaya başlama" error={errors.available_from}>
            <DateInput
              value={values.available_from}
              onChange={(event) => set({ available_from: event.target.value })}
            />
          </Field>
          {values.availability_kind === 'TARIH_ARALIGI' ? (
            <Field label="Son gün" error={errors.available_until}>
              <DateInput
                value={values.available_until}
                min={values.available_from || undefined}
                onChange={(event) => set({ available_until: event.target.value })}
              />
            </Field>
          ) : null}
        </div>
      )}
    </FormDialog>
  )
}
