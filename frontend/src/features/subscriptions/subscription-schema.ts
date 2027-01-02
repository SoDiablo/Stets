/**
 * "Yeni Abonelik" form rules. The backend checks the same (subscriptions/schemas.py:
 * SubscriptionCreate, FixedSubscriptionCreate); its messages are reused here.
 */
import { z } from 'zod'
import type { FixedSlotPeriodBody, FixedSubscriptionBody, SubscriptionCreateBody } from './types'

export const PERIOD_ORDER = 'Bitiş tarihi başlangıç tarihinden önce olamaz.'
export const PACKAGE_HOURS_REQUIRED = 'Paket abonelikte aylık saat hakkı zorunludur.'
export const PACKAGE_HOURS_POSITIVE = 'Saat hakkı 1 veya daha büyük bir tam sayı olmalıdır.'

export const FIXED_ON_THE_HOUR = 'Başlangıç saati tam saat olmalıdır (ör. 21:00).'

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/
const TIME = /^([01]\d|2[0-3]):[0-5]\d$/

export const subscriptionFormSchema = z
  .object({
    member_user_id: z.string().min(1, 'Üye seçin.'),
    subscription_type: z.enum(['SINIRSIZ', 'PAKET', 'SABIT_SAAT']),
    starts_on: z.string().regex(ISO_DATE, 'Başlangıç tarihi zorunludur.'),
    ends_on: z.string().regex(ISO_DATE, 'Bitiş tarihi zorunludur.'),
    package_hours: z.string(),
    facility_id: z.string(),
    fixed_weekday: z.string(),
    fixed_start_time: z.string(),
  })
  .superRefine((values, ctx) => {
    if (ISO_DATE.test(values.starts_on) && ISO_DATE.test(values.ends_on)) {
      if (values.ends_on < values.starts_on) {
        ctx.addIssue({ code: 'custom', path: ['ends_on'], message: PERIOD_ORDER })
      }
    }
    if (values.subscription_type === 'PAKET') {
      const hours = values.package_hours.trim()
      if (hours === '') {
        ctx.addIssue({ code: 'custom', path: ['package_hours'], message: PACKAGE_HOURS_REQUIRED })
      } else if (!/^\d+$/.test(hours) || Number(hours) < 1) {
        ctx.addIssue({ code: 'custom', path: ['package_hours'], message: PACKAGE_HOURS_POSITIVE })
      }
    }
    if (values.subscription_type === 'SABIT_SAAT') {
      if (values.facility_id === '') {
        ctx.addIssue({ code: 'custom', path: ['facility_id'], message: 'Alan seçin.' })
      }
      if (values.fixed_weekday === '') {
        ctx.addIssue({ code: 'custom', path: ['fixed_weekday'], message: 'Gün seçin.' })
      }
      if (!TIME.test(values.fixed_start_time)) {
        ctx.addIssue({
          code: 'custom',
          path: ['fixed_start_time'],
          message: 'Başlangıç saatini SS:DD biçiminde girin.',
        })
      } else if (!values.fixed_start_time.endsWith(':00')) {
        ctx.addIssue({ code: 'custom', path: ['fixed_start_time'], message: FIXED_ON_THE_HOUR })
      }
    }
  })

export type SubscriptionFormInput = z.input<typeof subscriptionFormSchema>
export type SubscriptionFormValues = z.output<typeof subscriptionFormSchema>

export const EMPTY_FORM: SubscriptionFormInput = {
  member_user_id: '',
  subscription_type: 'SINIRSIZ',
  starts_on: '',
  ends_on: '',
  package_hours: '',
  facility_id: '',
  fixed_weekday: '',
  fixed_start_time: '',
}

/** Body of POST /subscriptions (SINIRSIZ, PAKET); null for SABIT_SAAT (see toFixedBody). */
export function toCreateBody(values: SubscriptionFormValues): SubscriptionCreateBody | null {
  const common = {
    member_user_id: Number(values.member_user_id),
    starts_on: values.starts_on,
    ends_on: values.ends_on,
  }
  if (values.subscription_type === 'SINIRSIZ') {
    return { ...common, subscription_type: 'SINIRSIZ' }
  }
  if (values.subscription_type === 'PAKET') {
    return { ...common, subscription_type: 'PAKET', package_hours: Number(values.package_hours) }
  }
  return null
}

/** Body of POST /reservations/fixed-subscriptions[/preview]; null unless SABIT_SAAT. */
export function toFixedBody(values: SubscriptionFormValues): FixedSubscriptionBody | null {
  if (values.subscription_type !== 'SABIT_SAAT') return null
  return {
    member_user_id: Number(values.member_user_id),
    facility_id: Number(values.facility_id),
    starts_on: values.starts_on,
    ends_on: values.ends_on,
    fixed_weekday: Number(values.fixed_weekday),
    fixed_start_time: `${values.fixed_start_time}:00`,
  }
}

/** The preview body once area, day, time and dates are filled in (member not needed). */
export function previewBody(input: SubscriptionFormInput): FixedSlotPeriodBody | null {
  const { facility_id, fixed_weekday, fixed_start_time, starts_on, ends_on } = input
  if (input.subscription_type !== 'SABIT_SAAT') return null
  if (!facility_id || fixed_weekday === '' || !/^\d{2}:00$/.test(fixed_start_time)) return null
  if (!ISO_DATE.test(starts_on) || !ISO_DATE.test(ends_on) || ends_on < starts_on) return null
  return {
    facility_id: Number(facility_id),
    starts_on,
    ends_on,
    fixed_weekday: Number(fixed_weekday),
    fixed_start_time: `${fixed_start_time}:00`,
  }
}
