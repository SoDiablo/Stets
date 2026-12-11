/**
 * Form rules for Yeni Saha / Sahayı Düzenle and Durumu Değiştir — the backend checks the same
 * (FR-23, FR-25). Owner: Hilana — [F1] #17.
 */
import { z } from 'zod'
import { FACILITY_STATUSES } from './api'

const tidy = (value: string) => value.trim().replace(/\s+/g, ' ')

const requiredText = (label: string, max: number) =>
  z
    .string()
    .transform(tidy)
    .pipe(
      z
        .string()
        .min(1, `${label} zorunludur.`)
        .max(max, `${label} en fazla ${max} karakter olabilir.`),
    )

/** Empty text becomes `null`, so an optional field can also be cleared when editing. */
const optionalText = (label: string, max: number) =>
  z
    .string()
    .transform(tidy)
    .pipe(z.string().max(max, `${label} en fazla ${max} karakter olabilir.`))
    .transform((value) => value || null)

/** FR-23: capacity is optional; when given it is a whole number greater than 0. */
const capacity = z
  .string()
  .trim()
  .refine((value) => value === '' || /^\d+$/.test(value), 'Kapasite tam sayı olmalıdır.')
  .transform((value) => (value === '' ? null : Number(value)))
  .refine((value) => value === null || value > 0, "Kapasite 0'dan büyük olmalıdır.")

export const facilityFormSchema = z.object({
  name: requiredText('Saha adı', 120),
  facility_type: requiredText('Saha türü', 60),
  surface_type: optionalText('Zemin tipi', 60),
  location: optionalText('Konum', 190),
  capacity,
})

export type FacilityFormInput = z.input<typeof facilityFormSchema>
export type FacilityFormValues = z.output<typeof facilityFormSchema>

/** FR-25: the new status and a reason are both required. */
export const statusChangeSchema = z.object({
  status: z
    .string()
    .refine(
      (value) => (FACILITY_STATUSES as readonly string[]).includes(value),
      'Yeni durumu seçin.',
    ),
  reason: z
    .string()
    .trim()
    .min(1, 'Durum değişikliği için gerekçe yazın.')
    .max(500, 'Gerekçe en fazla 500 karakter olabilir.'),
})

export type StatusChangeInput = z.input<typeof statusChangeSchema>
export type StatusChangeValues = z.output<typeof statusChangeSchema>
