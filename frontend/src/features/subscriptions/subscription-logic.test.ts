import { describe, expect, it } from 'vitest'
import { weekdayOf, weeklyDates } from './fixed-slot-dates'
import {
  EMPTY_FORM,
  PACKAGE_HOURS_POSITIVE,
  PACKAGE_HOURS_REQUIRED,
  PERIOD_ORDER,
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

  it('needs whole positive package hours only for a package', () => {
    expect(check({ subscription_type: 'PAKET' }).errors).toEqual({
      package_hours: PACKAGE_HOURS_REQUIRED,
    })
    for (const hours of ['0', '-2', '1.5', 'sekiz']) {
      expect(check({ subscription_type: 'PAKET', package_hours: hours }).errors).toEqual({
        package_hours: PACKAGE_HOURS_POSITIVE,
      })
    }
    expect(check({ subscription_type: 'PAKET', package_hours: '8' }).result.success).toBe(true)
    // Ignored for other types.
    expect(check({ subscription_type: 'SINIRSIZ', package_hours: '0' }).result.success).toBe(true)
  })

  it('needs area, day and start time for a fixed-hour subscription', () => {
    expect(check({ subscription_type: 'SABIT_SAAT' }).errors).toEqual({
      facility_id: 'Alan seçin.',
      fixed_weekday: 'Gün seçin.',
      fixed_start_time: 'Başlangıç saatini SS:DD biçiminde girin.',
    })
  })

  it('builds the request body only for the types that can be saved', () => {
    const base = { ...EMPTY_FORM, member_user_id: '9', starts_on: '2027-01-04' }
    expect(toCreateBody({ ...base, ends_on: '2027-02-03', package_hours: '8' })).toEqual({
      member_user_id: 9,
      subscription_type: 'SINIRSIZ',
      starts_on: '2027-01-04',
      ends_on: '2027-02-03',
    })
    expect(
      toCreateBody({
        ...base,
        subscription_type: 'PAKET',
        ends_on: '2027-02-03',
        package_hours: '8',
      }),
    ).toEqual({
      member_user_id: 9,
      subscription_type: 'PAKET',
      starts_on: '2027-01-04',
      ends_on: '2027-02-03',
      package_hours: 8,
    })
    expect(toCreateBody({ ...base, subscription_type: 'SABIT_SAAT', ends_on: '2027-02-03' })).toBe(
      null,
    )
  })
})
