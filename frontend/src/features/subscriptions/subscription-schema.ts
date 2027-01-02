/**
 * "Yeni Abonelik" form rules. The backend checks the same (subscriptions/schemas.py:
 * SubscriptionCreate, FixedSubscriptionCreate); its messages are reused here.
 */
import { z } from 'zod'
import { customError, discountError, ruleValues, type PriceRule } from './money'
import type {
  FixedSlotPeriodBody,
  FixedSubscriptionBody,
  PlanChoiceBody,
  SubscriptionCreateBody,
} from './types'

export const PERIOD_ORDER = 'Bitiş tarihi başlangıç tarihinden önce olamaz.'
export const PLAN_REQUIRED = 'Bir abonelik planı seçin.'

export const FIXED_ON_THE_HOUR = 'Başlangıç saati tam saat olmalıdır (ör. 21:00).'

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/
const TIME = /^([01]\d|2[0-3]):[0-5]\d$/

const priceRule = z
  .object({ discount: z.string(), custom: z.string() })
  // The messages are shown by PriceBlock itself; here they only stop the form.
  .refine((rule) => !discountError(rule) && !customError(rule))

export const subscriptionFormSchema = z
  .object({
    member_user_id: z.string().min(1, 'Üye seçin.'),
    plan_id: z.string().min(1, PLAN_REQUIRED),
    // Type and hours follow the chosen plan.
    subscription_type: z.enum(['SINIRSIZ', 'PAKET', 'SABIT_SAAT']),
    starts_on: z.string().regex(ISO_DATE, 'Başlangıç tarihi zorunludur.'),
    ends_on: z.string().regex(ISO_DATE, 'Bitiş tarihi zorunludur.'),
    facility_id: z.string(),
    fixed_weekday: z.string(),
    fixed_start_time: z.string(),
    price: priceRule,
    price_reason: z.string().trim().max(500, 'Gerekçe en fazla 500 karakter olabilir.'),
    renewal: priceRule,
  })
  .superRefine((values, ctx) => {
    if (ISO_DATE.test(values.starts_on) && ISO_DATE.test(values.ends_on)) {
      if (values.ends_on < values.starts_on) {
        ctx.addIssue({ code: 'custom', path: ['ends_on'], message: PERIOD_ORDER })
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
  plan_id: '',
  subscription_type: 'SINIRSIZ',
  starts_on: '',
  ends_on: '',
  facility_id: '',
  fixed_weekday: '',
  fixed_start_time: '',
  price: { discount: '', custom: '' },
  price_reason: '',
  renewal: { discount: '', custom: '' },
}

function planChoice(values: SubscriptionFormValues): PlanChoiceBody {
  const now = ruleValues(values.price satisfies PriceRule)
  const next = ruleValues(values.renewal satisfies PriceRule)
  return {
    plan_id: Number(values.plan_id),
    ...(now.discount !== null && { discount_percent: now.discount }),
    ...(now.custom !== null && { custom_price: now.custom }),
    ...(values.price_reason !== '' && { price_reason: values.price_reason }),
    ...(next.discount !== null && { renewal_discount_percent: next.discount }),
    ...(next.custom !== null && { renewal_price: next.custom }),
  }
}

/** Body of POST /subscriptions (SINIRSIZ, PAKET); null for SABIT_SAAT (see toFixedBody). */
export function toCreateBody(
  values: SubscriptionFormValues,
  packageHours: number | null,
): SubscriptionCreateBody | null {
  const common = {
    ...planChoice(values),
    member_user_id: Number(values.member_user_id),
    starts_on: values.starts_on,
    ends_on: values.ends_on,
  }
  if (values.subscription_type === 'SINIRSIZ') {
    return { ...common, subscription_type: 'SINIRSIZ' }
  }
  if (values.subscription_type === 'PAKET') {
    return { ...common, subscription_type: 'PAKET', package_hours: Number(packageHours) }
  }
  return null
}

/** Body of POST /reservations/fixed-subscriptions[/preview]; null unless SABIT_SAAT. */
export function toFixedBody(values: SubscriptionFormValues): FixedSubscriptionBody | null {
  if (values.subscription_type !== 'SABIT_SAAT') return null
  return {
    ...planChoice(values),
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
