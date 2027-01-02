import { describe, expect, it } from 'vitest'
import { weekdayOf, weeklyDates } from './fixed-slot-dates'
import {
  EMPTY_FORM,
  PERIOD_ORDER,
  PLAN_REQUIRED,
  subscriptionFormSchema,
  toCreateBody,
  type SubscriptionFormInput,
} from './subscription-schema'

const TUESDAY = 1

describe('weeklyDates (same rules as backend fixed_slots.weekly_dates)', () => {
  it('lists every matching weekday, both ends included', () => {
    expect(weeklyDates('2027-01-05', '2027-02-02', TUESDAY)).toEqual([
      '2027-01-05',
      '2027-01-12',
      '2027-01-19',
      '2027-01-26',
      '2027-02-02',
    ])
  })

  it('starts at the first matching weekday and crosses the year end', () => {
    expect(weeklyDates('2027-01-06', '2027-01-20', TUESDAY)).toEqual(['2027-01-12', '2027-01-19'])
    expect(weeklyDates('2026-12-28', '2027-01-11', 0)).toEqual([
      '2026-12-28',
      '2027-01-04',
      '2027-01-11',
    ])
  })

  it('gives nothing for a reversed, incomplete or weekday-less period', () => {
    expect(weeklyDates('2027-02-02', '2027-01-05', TUESDAY)).toEqual([])
    expect(weeklyDates('', '2027-01-05', TUESDAY)).toEqual([])
    expect(weeklyDates('2027-01-06', '2027-01-11', TUESDAY)).toEqual([])
    expect(weeklyDates('2027-01-05', '2027-02-02', 7)).toEqual([])
  })

  it('numbers the weekdays from Monday', () => {
    expect(weekdayOf('2027-01-04')).toBe(0) // Monday
    expect(weekdayOf('2027-01-10')).toBe(6) // Sunday
    expect(weekdayOf('not a date')).toBeNull()
  })
})

function check(overrides: Partial<SubscriptionFormInput>) {
  const result = subscriptionFormSchema.safeParse({
    ...EMPTY_FORM,
    member_user_id: '9',
    plan_id: '1',
    starts_on: '2027-01-04',
    ends_on: '2027-02-03',
    ...overrides,
  })
  const errors = Object.fromEntries(
    (result.error?.issues ?? []).map((issue) => [issue.path.join('.'), issue.message]),
  )
  return { result, errors }
}

describe('subscription form rules', () => {
  it('needs a member and both dates', () => {
    const { errors } = check({ member_user_id: '', starts_on: '', ends_on: '' })
    expect(errors).toEqual({
      member_user_id: 'Üye seçin.',
      starts_on: 'Başlangıç tarihi zorunludur.',
      ends_on: 'Bitiş tarihi zorunludur.',
    })
  })

  it('refuses an end before the start and allows a one-day period', () => {
    expect(check({ ends_on: '2027-01-03' }).errors).toEqual({ ends_on: PERIOD_ORDER })
    expect(check({ ends_on: '2027-01-04' }).result.success).toBe(true)
  })

  it('needs a plan, and refuses a discount or price that is not a number', () => {
    expect(check({ plan_id: '' }).errors).toEqual({ plan_id: PLAN_REQUIRED })
    for (const price of [
      { discount: '101', custom: '' },
      { discount: '', custom: 'bin' },
    ]) {
      expect(check({ price }).result.success).toBe(false)
      expect(check({ renewal: price }).result.success).toBe(false)
    }
    expect(check({ price: { discount: '12,5', custom: '' } }).result.success).toBe(true)
  })

  it('needs area, day and start time for a fixed-hour subscription', () => {
    expect(check({ subscription_type: 'SABIT_SAAT' }).errors).toEqual({
      facility_id: 'Alan seçin.',
      fixed_weekday: 'Gün seçin.',
      fixed_start_time: 'Başlangıç saatini SS:DD biçiminde girin.',
    })
  })

  it('builds the request body only for the types that can be saved', () => {
    const base = {
      ...EMPTY_FORM,
      member_user_id: '9',
      plan_id: '2',
      starts_on: '2027-01-04',
      ends_on: '2027-02-03',
    }
    const common = {
      member_user_id: 9,
      plan_id: 2,
      starts_on: '2027-01-04',
      ends_on: '2027-02-03',
    }
    expect(toCreateBody(base, null)).toEqual({ ...common, subscription_type: 'SINIRSIZ' })
    expect(
      toCreateBody(
        {
          ...base,
          subscription_type: 'PAKET',
          price: { discount: '10', custom: '' },
          price_reason: 'Düzenli üye',
          renewal: { discount: '', custom: '1.250,50' },
        },
        8,
      ),
    ).toEqual({
      ...common,
      subscription_type: 'PAKET',
      package_hours: 8,
      discount_percent: '10',
      price_reason: 'Düzenli üye',
      renewal_price: '1250.50',
    })
    expect(toCreateBody({ ...base, subscription_type: 'SABIT_SAAT' }, null)).toBe(null)
  })
})
