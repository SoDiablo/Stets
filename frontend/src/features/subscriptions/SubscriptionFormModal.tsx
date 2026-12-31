/**
 * "Yeni Abonelik" (P3-L1). Yönetici / Teknik Personel define a subscription on a member account.
 *
 * SINIRSIZ and PAKET are sent through `onSubmit`. SABIT_SAAT shows its fields and the weekly
 * date preview, but cannot be saved yet: it is opened together with all its reservations in one
 * transaction, and that needs the reservation interface (P3-H1). The save button stays disabled
 * for it and `onSubmit` is never called with it.
 */
import { zodResolver } from '@hookform/resolvers/zod'
import { useId, useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { ApiError } from '../../shared/api/client'
import { subscriptionTypeLabel, type SubscriptionType } from '../../shared/labels/tr'
import { Button } from '../../shared/ui/Button'
import { DateInput, Field, Input, Select } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { SearchInput } from '../../shared/ui/Toolbar'
import { weeklyDates } from './fixed-slot-dates'
import { FixedSlotPreview } from './FixedSlotPreview'
import { WEEKDAYS } from './labels'
import {
  EMPTY_FORM,
  subscriptionFormSchema,
  toCreateBody,
  type SubscriptionFormInput,
  type SubscriptionFormValues,
} from './subscription-schema'
import styles from './Subscriptions.module.css'
import type { FacilityOption, MemberOption, SubscriptionCreateBody } from './types'

const TYPES: readonly SubscriptionType[] = ['SINIRSIZ', 'PAKET', 'SABIT_SAAT']
const TYPE_HINT: Record<SubscriptionType, string> = {
  SINIRSIZ: 'Geçerlilik süresince açık alanlara sınırsız giriş.',
  PAKET: 'Dönem için saat hakkı; her randevu 1 saat düşer.',
  SABIT_SAAT: 'Her hafta aynı gün ve saatte, seçilen alanda randevu.',
}
const SERVER_FIELDS = ['member_user_id', 'starts_on', 'ends_on', 'package_hours'] as const
const MIN_SEARCH = 2

export interface MemberSearch {
  /** The text the options belong to. */
  query: string
  state: 'pending' | 'error' | 'success'
  options: readonly MemberOption[]
}

export interface SubscriptionFormModalProps {
  onClose: () => void
  /** Saves a SINIRSIZ or PAKET subscription; reject with ApiError to show the server's message. */
  onSubmit: (body: SubscriptionCreateBody) => Promise<unknown>
  /** Called with the search text (at least 2 letters); the answer comes back in `members`. */
  onMemberSearch: (query: string) => void
  members: MemberSearch | null
  /** Areas for a fixed-hour subscription. */
  facilities: readonly FacilityOption[]
  /** Result of the fixed-hour conflict check; null while it is not available. */
  conflicts?: Readonly<Record<string, string>> | null
}

function memberHint(search: string, members: MemberSearch | null): string {
  if (search.length < MIN_SEARCH) return 'Aramak için en az 2 harf yazın.'
  if (!members || members.query !== search || members.state === 'pending') {
    return 'Üyeler aranıyor…'
  }
  if (members.state === 'error') return 'Üyeler yüklenemedi. Aramayı tekrar deneyin.'
  if (members.options.length === 0) return 'Bu aramaya uyan aktif üye yok.'
  return 'Yalnızca aktif üye hesapları listelenir.'
}

export function SubscriptionFormModal({
  onClose,
  onSubmit,
  onMemberSearch,
  members,
  facilities,
  conflicts = null,
}: SubscriptionFormModalProps) {
  const formId = useId()
  const [search, setSearch] = useState('')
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
  const [type, startsOn, endsOn, weekday, startTime] = useWatch({
    control,
    name: ['subscription_type', 'starts_on', 'ends_on', 'fixed_weekday', 'fixed_start_time'],
  })
  const fixedHour = type === 'SABIT_SAAT'
  const options = members && members.query === search ? members.options : []

  const save = async (values: SubscriptionFormValues) => {
    const body = toCreateBody(values)
    if (!body) return // SABIT_SAAT: not available yet (the button is disabled as well)
    setFailure(null)
    setSaving(true)
    try {
      await onSubmit(body)
    } catch (error) {
      setSaving(false)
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
            disabled={fixedHour}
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
        <SearchInput
          label="Üye ara"
          placeholder="Üye adı veya e-posta ile ara"
          onSearch={(text) => {
            setSearch(text)
            setValue('member_user_id', '') // the old choice is not in the new results
            if (text.length >= MIN_SEARCH) onMemberSearch(text)
          }}
        />
        <Field
          label="Üye"
          error={errors.member_user_id?.message}
          hint={memberHint(search, members)}
        >
          <Select {...register('member_user_id')}>
            <option value="">Üye seçin</option>
            {options.map((member) => (
              <option key={member.user_id} value={member.user_id}>
                {member.full_name} · {member.email}
              </option>
            ))}
          </Select>
        </Field>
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
                {facilities.map((facility) => (
                  <option key={facility.facility_id} value={facility.facility_id}>
                    {facility.name}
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
                hint="Her randevu 1 saattir."
              >
                <Input type="time" step={3600} {...register('fixed_start_time')} />
              </Field>
            </div>
            <InlineAlert tone="info" title="Sabit saatli abonelik henüz kaydedilemiyor">
              Bu tür, randevularıyla birlikte tek seferde açılır; randevu altyapısı hazır olduğunda
              kullanıma açılacak. Haftalık tarihleri aşağıda önizleyebilirsiniz.
            </InlineAlert>
            {weekday !== '' && startTime !== '' ? (
              <FixedSlotPreview
                dates={weeklyDates(startsOn, endsOn, Number(weekday))}
                weekday={Number(weekday)}
                startTime={startTime}
                conflicts={conflicts}
              />
            ) : null}
          </>
        ) : null}
      </form>
    </Modal>
  )
}
