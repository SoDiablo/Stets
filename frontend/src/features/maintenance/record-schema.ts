/**
 * Form rules for "Bakım Kaydı Ekle" — the backend checks the same (FR-29, FR-32, BR-13).
 * Owner: Hilana — [F3] #19.
 */
import { z } from 'zod'
import { MAINTENANCE_TYPES } from './api'

/** Today's calendar date in Europe/Istanbul as "YYYY-MM-DD" (the server's "today"). */
export function todayIso(now: Date = new Date()): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Istanbul' }).format(now)
}

/** "Diğer" in the type select: the user writes the type (e.g. "Onarım", FR-32). */
export const OTHER_TYPE = 'DIGER'

const tidy = (value: string) => value.trim().replace(/\s+/g, ' ')

export const recordFormSchema = z
  .object({
    target: z.enum(['facility', 'equipment']),
    facility_id: z.string(),
    equipment_id: z.string(),
    plan_id: z.string(),
    type_choice: z.string(),
    type_other: z.string().transform(tidy),
    maintenance_date: z
      .string()
      .trim()
      .refine((value) => /^\d{4}-\d{2}-\d{2}$/.test(value), 'Bakım tarihini girin.')
      .refine((value) => value <= todayIso(), 'Bakım tarihi gelecekte olamaz.'),
    materials_used: z
      .string()
      .transform(tidy)
      .pipe(z.string().max(500, 'Malzeme en fazla 500 karakter olabilir.')),
    duration_min: z
      .string()
      .trim()
      .refine((value) => value === '' || /^\d+$/.test(value), 'Süre dakika olarak girilmelidir.')
      .refine((value) => value === '' || Number(value) > 0, "Süre 0'dan büyük olmalıdır."),
    notes: z.string().trim().pipe(z.string().max(1000, 'Notlar en fazla 1000 karakter olabilir.')),
  })
  .superRefine((values, context) => {
    // BR-13: exactly one target.
    if (values.target === 'facility' && !/^\d+$/.test(values.facility_id)) {
      context.addIssue({ code: 'custom', path: ['facility_id'], message: 'Sahayı seçin.' })
    }
    if (values.target === 'equipment' && !/^\d+$/.test(values.equipment_id)) {
      context.addIssue({ code: 'custom', path: ['equipment_id'], message: 'Ekipmanı seçin.' })
    }
    const known = (MAINTENANCE_TYPES as readonly string[]).includes(values.type_choice)
    if (!known && values.type_choice !== OTHER_TYPE) {
      context.addIssue({ code: 'custom', path: ['type_choice'], message: 'İşlemi seçin.' })
    }
    if (values.type_choice === OTHER_TYPE && values.type_other === '') {
      context.addIssue({ code: 'custom', path: ['type_other'], message: 'İşlemi yazın.' })
    }
    if (values.type_other.length > 60) {
      context.addIssue({
        code: 'custom',
        path: ['type_other'],
        message: 'İşlem en fazla 60 karakter olabilir.',
      })
    }
  })

export type RecordFormInput = z.input<typeof recordFormSchema>
export type RecordFormValues = z.output<typeof recordFormSchema>
