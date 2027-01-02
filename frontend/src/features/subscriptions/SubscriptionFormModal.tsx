/**
 * "Yeni Abonelik" (P3-L1). Yönetici / Teknik Personel define a subscription on a member account.
 *
 * The member is chosen with the shared member search and shown with the booking member card.
 * A plan card (#175) gives the type, the hours, the list price and, for a monthly plan, the end
 * date; staff only add a discount or a special price. SINIRSIZ and PAKET are saved through `onSubmit` (POST /subscriptions). SABIT_SAAT is opened
 * with all its weekly reservations at once through `onSubmitFixed`
 * (POST /reservations/fixed-subscriptions); before that the weeks are checked with `onPreview`,
 * and the form cannot be saved while a week is taken, closed or outside the working hours.
 */
import { zodResolver } from '@hookform/resolvers/zod'
import { useQuery } from '@tanstack/react-query'
import { useEffect, useId, useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { ApiError } from '../../shared/api/client'
import { formatDate, todayIso } from '../../shared/format'
import { Button } from '../../shared/ui/Button'
import { TimeInput, DateInput, Field, Input, Select } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { SearchSelect } from '../../shared/ui/SearchSelect'
import { Skeleton } from '../../shared/ui/States'
import { memberKeys, membersApi, type Member } from '../members/api'
import { MemberEditModal } from '../members/MemberEditModal'
import { reservationKeys, reservationsApi } from '../reservations/api'
import { MemberCard } from '../reservations/MemberCard'
import { subscriptionKeys } from './api'
import { weeklyDates } from './fixed-slot-dates'
import { FixedSlotPreview } from './FixedSlotPreview'
import { WEEKDAYS } from './labels'
import { plansApi, planKeys } from './plan-api'
import { PlanPicker } from './PlanCards'
import { PriceBlock } from './PriceBlock'
import {
  EMPTY_FORM,
  previewBody,
  subscriptionFormSchema,
  toCreateBody,
  toFixedBody,
  type SubscriptionFormInput,
  type SubscriptionFormValues,
} from './subscription-schema'
import styles from './Subscriptions.module.css'
import type {
  FacilityOption,
  FixedSlotPeriodBody,
  FixedSubscriptionBody,
  SlotCheck,
  SubscriptionCreateBody,
} from './types'

const SERVER_FIELDS = [
  'member_user_id',
  'plan_id',
  'starts_on',
  'ends_on',
  'facility_id',
  'fixed_weekday',
  'fixed_start_time',
] as const
/** Weeks already past are simply not booked; they are not a conflict. */
const PAST = 'Geçmiş saat'

const searchActive = async (text: string, signal: AbortSignal) => {
  const page = await membersApi.list(text, 1, signal)
  const items = page.items.filter((member) => member.is_active)
  return { ...page, items, total: page.total - (page.items.length - items.length) }
}

export interface SubscriptionFormModalProps {
  /** Called when the dialog closes, saved or not. */
  onClose: () => void
  /** The member is known already (just created): no search. */
  member?: Member
  /** Saves a SINIRSIZ or PAKET subscription; reject with ApiError to show the server's message. */
  onSubmit: (body: SubscriptionCreateBody) => Promise<unknown>
  /** Opens a SABIT_SAAT subscription with all its reservations. */
  onSubmitFixed: (body: FixedSubscriptionBody) => Promise<unknown>
  /** Checks every week of a fixed-hour period (nothing is saved). */
  onPreview: (body: FixedSlotPeriodBody) => Promise<SlotCheck[]>
  /** Bookable areas for a fixed-hour subscription. */
  areas: readonly FacilityOption[]
}

export function SubscriptionFormModal({
  onClose,
  onSubmit,
  onSubmitFixed,
  onPreview,
  areas,
  member: given,
}: SubscriptionFormModalProps) {
  const formId = useId()
  const [member, setMember] = useState<Member | null>(given ?? null)
  const [editing, setEditing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [failure, setFailure] = useState<string | null>(null)
  // "Tarihi elle değiştir": the end of a monthly plan is no longer worked out.
  const [manualEnd, setManualEnd] = useState(false)
  // The server found a subscription of the same type on these dates; staff must confirm.
  const [overlap, setOverlap] = useState<string | null>(null)
  const {
    register,
    control,
    handleSubmit,
    setError,
    setFocus,
    setValue,
    formState: { errors },
  } = useForm<SubscriptionFormInput, unknown, SubscriptionFormValues>({
    resolver: zodResolver(subscriptionFormSchema),
    defaultValues: {
      ...EMPTY_FORM,
      member_user_id: given ? String(given.user_id) : '',
      starts_on: todayIso(),
    },
  })
  const input = useWatch({ control }) as SubscriptionFormInput
  const fixedHour = input.subscription_type === 'SABIT_SAAT'
  const plans = useQuery({
    queryKey: planKeys.list(true),
    queryFn: ({ signal }) => plansApi.list(true, signal),
  })
  const plan = plans.data?.find((item) => String(item.plan_id) === input.plan_id)
  const automaticEnd = plan?.duration_kind === 'AYLIK' && !manualEnd
  const quoteEnd = automaticEnd ? '' : input.ends_on
  const quote = useQuery({
    queryKey: planKeys.quote(plan?.plan_id ?? 0, input.starts_on, quoteEnd),
    queryFn: ({ signal }) => plansApi.quote(plan?.plan_id ?? 0, input.starts_on, quoteEnd, signal),
    enabled:
      plan !== undefined && input.starts_on !== '' && (automaticEnd || quoteEnd >= input.starts_on),
  })
  const quotedEnd = automaticEnd ? quote.data?.ends_on : undefined
  useEffect(() => {
    if (quotedEnd) setValue('ends_on', quotedEnd, { shouldValidate: true })
  }, [quotedEnd, setValue])
  const period = previewBody(input)
  const info = useQuery({
    queryKey: reservationKeys.member(member?.user_id ?? 0),
    queryFn: ({ signal }) => reservationsApi.member(member?.user_id ?? 0, signal),
    enabled: member !== null,
  })
  const preview = useQuery({
    queryKey: subscriptionKeys.preview(period ?? ({} as FixedSlotPeriodBody)),
    queryFn: () => onPreview(period as FixedSlotPeriodBody),
    enabled: period !== null,
  })
  const checks = (preview.data ?? []).filter((check) => check.problem !== PAST)
  const blocked = checks.filter((check) => check.problem !== null)
  const cannotSave =
    (automaticEnd && quote.isFetching) ||
    (fixedHour && (preview.isPending || blocked.length > 0 || !checks.length))

  const save = async (values: SubscriptionFormValues, confirmed: boolean) => {
    setFailure(null)
    setOverlap(null)
    setSaving(true)
    try {
      const confirm = confirmed ? { confirm_overlap: true } : {}
      const fixed = toFixedBody(values)
      if (fixed) await onSubmitFixed({ ...fixed, ...confirm })
      else {
        const body = toCreateBody(values, plan?.package_hours ?? null) as SubscriptionCreateBody
        await onSubmit({ ...body, ...confirm })
      }
    } catch (error) {
      setSaving(false)
      if (error instanceof ApiError && error.details?.overlapping_subscription_ids) {
        setOverlap(error.message)
        return
      }
      if (fixedHour) void preview.refetch() // a week may have been taken meanwhile
      const fields = error instanceof ApiError ? error.fieldErrors : {}
      const invalid = SERVER_FIELDS.filter((name) => fields[name])
      for (const name of invalid) setError(name, { message: fields[name] })
      if (invalid.length > 0) setFocus(invalid[0])
      else setFailure(error instanceof ApiError ? error.message : 'Beklenmeyen bir hata oluştu.')
      return
    }
    onClose()
  }

  return (
    <>
      <Modal
        open
        wide
        onClose={saving ? () => undefined : onClose}
        title={given ? `Yeni Abonelik: ${given.full_name}` : 'Yeni Abonelik'}
        footer={
          <>
            <Button variant="secondary" onClick={onClose} disabled={saving}>
              {given ? 'Şimdi Değil' : 'Vazgeç'}
            </Button>
            <Button
              type="submit"
              form={formId}
              busy={saving}
              busyText="Kaydediliyor…"
              disabled={cannotSave}
            >
              {overlap ? 'Yine de Oluştur' : 'Aboneliği Oluştur'}
            </Button>
          </>
        }
      >
        <form
          id={formId}
          className={styles.form}
          noValidate
          onSubmit={handleSubmit((values) => void save(values, overlap !== null))}
          onChange={() => setOverlap(null)}
        >
          {failure ? (
            <InlineAlert tone="danger" title="Abonelik oluşturulamadı. ">
              {failure}
            </InlineAlert>
          ) : null}
          {given ? null : (
            <SearchSelect
              label="Üye"
              placeholder="Ad soyad, telefon veya e-posta"
              hint="Yalnızca aktif üye hesapları listelenir."
              error={errors.member_user_id?.message}
              queryKey={memberKeys.search}
              search={searchActive}
              itemKey={(item) => item.user_id}
              renderItem={(item) => (
                <>
                  <span>{item.full_name}</span>
                  <span className={styles.muted}>{item.phone ?? item.email}</span>
                </>
              )}
              onSelect={(item) => {
                setMember(item)
                setValue('member_user_id', String(item.user_id), { shouldValidate: true })
              }}
              onType={() => {
                setMember(null)
                setValue('member_user_id', '')
              }}
            />
          )}
          {member ? (
            <MemberCard name={member.full_name} info={info.data} onEdit={() => setEditing(true)} />
          ) : null}
          {plans.isPending ? (
            <Skeleton lines={4} label="Planlar yükleniyor" />
          ) : plans.isError ? (
            <InlineAlert tone="danger" title="Planlar yüklenemedi. ">
              <Button variant="ghost" onClick={() => void plans.refetch()}>
                Tekrar Dene
              </Button>
            </InlineAlert>
          ) : plans.data.length === 0 ? (
            <InlineAlert tone="warning" title="Sunulan plan yok. ">
              Abonelik Planları sayfasından bir plan ekleyin veya aktif yapın.
            </InlineAlert>
          ) : (
            <PlanPicker
              plans={plans.data}
              value={plan?.plan_id ?? null}
              error={errors.plan_id?.message}
              onChange={(next) => {
                setValue('plan_id', String(next.plan_id), { shouldValidate: true })
                setValue('subscription_type', next.subscription_type)
                setManualEnd(false)
                if (next.duration_kind !== 'AYLIK') setValue('ends_on', '')
              }}
            />
          )}
          <div className={styles.pair}>
            <Field label="Başlangıç tarihi" error={errors.starts_on?.message}>
              <DateInput {...register('starts_on')} />
            </Field>
            {automaticEnd ? (
              <Field
                label="Bitiş tarihi"
                hint={
                  <>
                    {quote.data ? `${quote.data.days} gün, otomatik. ` : 'Hesaplanıyor… '}
                    <button
                      type="button"
                      className={styles.linkButton}
                      onClick={() => setManualEnd(true)}
                    >
                      Tarihi elle değiştir
                    </button>
                  </>
                }
              >
                <Input readOnly value={quote.data ? formatDate(quote.data.ends_on) : ''} />
              </Field>
            ) : (
              <Field
                label="Bitiş tarihi"
                error={errors.ends_on?.message}
                hint={quote.data ? `${quote.data.days} gün` : undefined}
              >
                <DateInput {...register('ends_on')} />
              </Field>
            )}
          </div>
          {fixedHour ? (
            <>
              <Field label="Alan" error={errors.facility_id?.message}>
                <Select {...register('facility_id')}>
                  <option value="">Alan seçin</option>
                  {areas.map((area) => (
                    <option key={area.facility_id} value={area.facility_id}>
                      {area.name}
                    </option>
                  ))}
                </Select>
              </Field>
              <div className={styles.pair}>
                <Field label="Gün" error={errors.fixed_weekday?.message}>
                  <Select {...register('fixed_weekday')}>
                    <option value="">Gün seçin</option>
                    {WEEKDAYS.map((day, index) => (
                      <option key={day} value={index}>
                        {day}
                      </option>
                    ))}
                  </Select>
                </Field>
                <Field
                  label="Başlangıç saati"
                  error={errors.fixed_start_time?.message}
                  hint="Tam saat; her randevu 1 saattir."
                >
                  <TimeInput step={3600} {...register('fixed_start_time')} />
                </Field>
              </div>
              {period ? (
                <>
                  <FixedSlotPreview
                    dates={
                      preview.data
                        ? checks.map((check) => check.day)
                        : weeklyDates(period.starts_on, period.ends_on, period.fixed_weekday)
                    }
                    weekday={period.fixed_weekday}
                    startTime={period.fixed_start_time.slice(0, 5)}
                    conflicts={
                      preview.data
                        ? Object.fromEntries(
                            blocked.map((check) => [check.day, check.problem as string]),
                          )
                        : null
                    }
                  />
                  {preview.isError ? (
                    <InlineAlert tone="warning">
                      Tarihler kontrol edilemedi.{' '}
                      {preview.error instanceof ApiError ? preview.error.message : ''}
                    </InlineAlert>
                  ) : null}
                  {preview.data && checks.length < (preview.data ?? []).length ? (
                    <p className={styles.muted}>Geçmiş haftalar için randevu oluşturulmaz.</p>
                  ) : null}
                </>
              ) : null}
            </>
          ) : null}
          {plan && quote.data ? (
            <>
              <PriceBlock
                title="Bu dönemin fiyatı"
                hint="İndirim veya özel fiyat yalnızca bu üye için geçerlidir; planın fiyatı değişmez."
                listPrice={quote.data.list_price}
                listLabel={plan.duration_kind === 'AYLIK' ? 'Liste fiyatı' : 'Güne göre fiyat'}
                value={input.price}
                onChange={(next) => setValue('price', next)}
              />
              {input.price.discount || input.price.custom ? (
                <Field label="Gerekçe (isteğe bağlı)" error={errors.price_reason?.message}>
                  <Input
                    autoComplete="off"
                    placeholder="ör. Düzenli üye"
                    {...register('price_reason')}
                  />
                </Field>
              ) : null}
              <PriceBlock
                title="Yenileme fiyatı (sonraki dönem)"
                hint="Boş bırakılırsa: plan fiyatı, indirimsiz. Girilen indirim yalnızca bir kez kullanılır."
                listPrice={quote.data.list_price}
                listLabel="Planın bugünkü fiyatı"
                value={input.renewal}
                onChange={(next) => setValue('renewal', next)}
              />
            </>
          ) : null}
          {overlap ? (
            <InlineAlert tone="warning" title="Çakışan abonelik. ">
              {overlap}
            </InlineAlert>
          ) : null}
        </form>
      </Modal>
      {editing && member ? (
        // Beside the dialog, not inside its form (same as the booking dialog).
        <MemberEditModal
          member={info.data ?? member}
          onClose={() => {
            setEditing(false)
            void info.refetch()
          }}
        />
      ) : null}
    </>
  )
}
