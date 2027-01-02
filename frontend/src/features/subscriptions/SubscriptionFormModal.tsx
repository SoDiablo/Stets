/**
 * "Yeni Abonelik" (P3-L1). Yönetici / Teknik Personel define a subscription on a member account.
 *
 * The member is chosen with the shared member search and shown with the booking member card.
 * SINIRSIZ and PAKET are saved through `onSubmit` (POST /subscriptions). SABIT_SAAT is opened
 * with all its weekly reservations at once through `onSubmitFixed`
 * (POST /reservations/fixed-subscriptions); before that the weeks are checked with `onPreview`,
 * and the form cannot be saved while a week is taken, closed or outside the working hours.
 */
import { zodResolver } from '@hookform/resolvers/zod'
import { useQuery } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { ApiError } from '../../shared/api/client'
import { subscriptionTypeLabel, type SubscriptionType } from '../../shared/labels/tr'
import { Button } from '../../shared/ui/Button'
import { TimeInput, DateInput, Field, Input, Select } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { SearchSelect } from '../../shared/ui/SearchSelect'
import { memberKeys, membersApi, type Member } from '../members/api'
import { MemberEditModal } from '../members/MemberEditModal'
import { reservationKeys, reservationsApi } from '../reservations/api'
import { MemberCard } from '../reservations/MemberCard'
import { subscriptionKeys } from './api'
import { weeklyDates } from './fixed-slot-dates'
import { FixedSlotPreview } from './FixedSlotPreview'
import { WEEKDAYS } from './labels'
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

const TYPES: readonly SubscriptionType[] = ['SINIRSIZ', 'PAKET', 'SABIT_SAAT']
const TYPE_HINT: Record<SubscriptionType, string> = {
  SINIRSIZ: 'Geçerlilik süresince açık alanlara sınırsız giriş.',
  PAKET: 'Dönem için saat hakkı; her randevu 1 saat düşer.',
  SABIT_SAAT: 'Her hafta aynı gün ve saatte, seçilen alanda randevu.',
}
const SERVER_FIELDS = [
  'member_user_id',
  'starts_on',
  'ends_on',
  'package_hours',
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
  onClose: () => void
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
}: SubscriptionFormModalProps) {
  const formId = useId()
  const [member, setMember] = useState<Member | null>(null)
  const [editing, setEditing] = useState(false)
  const [saving, setSaving] = useState(false)
  const [failure, setFailure] = useState<string | null>(null)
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
    defaultValues: EMPTY_FORM,
  })
  const input = useWatch({ control }) as SubscriptionFormInput
  const type = input.subscription_type ?? 'SINIRSIZ'
  const fixedHour = type === 'SABIT_SAAT'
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
  const cannotSave = fixedHour && (preview.isPending || blocked.length > 0 || !checks.length)

  const save = async (values: SubscriptionFormValues) => {
    setFailure(null)
    setSaving(true)
    try {
      const fixed = toFixedBody(values)
      if (fixed) await onSubmitFixed(fixed)
      else await onSubmit(toCreateBody(values) as SubscriptionCreateBody)
    } catch (error) {
      setSaving(false)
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
        onClose={saving ? () => undefined : onClose}
        title="Yeni Abonelik"
        footer={
          <>
            <Button variant="secondary" onClick={onClose} disabled={saving}>
              Vazgeç
            </Button>
            <Button
              type="submit"
              form={formId}
              busy={saving}
              busyText="Kaydediliyor…"
              disabled={cannotSave}
            >
              Aboneliği Oluştur
            </Button>
          </>
        }
      >
        <form
          id={formId}
          className={styles.form}
          noValidate
          onSubmit={handleSubmit((values) => void save(values))}
        >
          {failure ? (
            <InlineAlert tone="danger" title="Abonelik oluşturulamadı. ">
              {failure}
            </InlineAlert>
          ) : null}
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
          {member ? (
            <MemberCard name={member.full_name} info={info.data} onEdit={() => setEditing(true)} />
          ) : null}
          <Field label="Abonelik türü" hint={TYPE_HINT[type]}>
            <Select {...register('subscription_type')}>
              {TYPES.map((item) => (
                <option key={item} value={item}>
                  {subscriptionTypeLabel[item]}
                </option>
              ))}
            </Select>
          </Field>
          <div className={styles.pair}>
            <Field label="Başlangıç tarihi" error={errors.starts_on?.message}>
              <DateInput {...register('starts_on')} />
            </Field>
            <Field label="Bitiş tarihi" error={errors.ends_on?.message}>
              <DateInput {...register('ends_on')} />
            </Field>
          </div>
          {type === 'PAKET' ? (
            <Field
              label="Saat hakkı"
              error={errors.package_hours?.message}
              hint="Dönem boyunca kullanılabilecek toplam saat."
            >
              <Input inputMode="numeric" autoComplete="off" {...register('package_hours')} />
            </Field>
          ) : null}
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
