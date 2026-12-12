/**
 * Form rules for "Bakım Planı Ekle" — the backend checks the same (FR-27, FR-28, BR-11).
 * Owner: Hilana — [F2] #18.
 */
import { z } from 'zod'
import { MAINTENANCE_TYPES, type MaintenanceType } from './api'

const DAY_MS = 24 * 60 * 60 * 1000
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/

/** BR-11 / FR-28: next date = last date + period, as a calendar date ("YYYY-MM-DD"). */
export function addDays(isoDate: string, days: number): string {
  const [year, month, day] = isoDate.split('-').map(Number)
  return new Date(Date.UTC(year, month - 1, day) + days * DAY_MS).toISOString().slice(0, 10)
}

const optionalDate = z
  .string()
  .trim()
  .refine((value) => value === '' || ISO_DATE.test(value), 'Geçerli bir tarih girin.')

export const planFormSchema = z
  .object({
    facility_id: z
      .string()
      .refine((value) => /^\d+$/.test(value), 'Sahayı seçin.')
      .transform(Number),
    maintenance_type: z
      .string()
      .refine(
        (value) => (MAINTENANCE_TYPES as readonly string[]).includes(value),
        'Bakım türünü seçin.',
      )
      .transform((value) => value as MaintenanceType),
    period_days: z
      .string()
      .trim()
      .refine((value) => /^\d+$/.test(value), 'Periyot gün sayısı olarak girilmelidir.')
      .transform(Number)
      .refine((value) => value >= 1 && value <= 365, 'Periyot 1 ile 365 gün arasında olmalıdır.'),
    last_date: optionalDate,
    next_date: optionalDate,
  })
  .superRefine((values, context) => {
    if (values.last_date === '' && values.next_date === '') {
      context.addIssue({
        code: 'custom',
        path: ['next_date'],
        message: 'Son bakım tarihi yoksa ilk planlı bakım tarihini girin.',
      })
    }
  })

export type PlanFormInput = z.input<typeof planFormSchema>
export type PlanFormValues = z.output<typeof planFormSchema>
