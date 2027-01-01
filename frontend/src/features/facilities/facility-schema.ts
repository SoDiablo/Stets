/**
 * Form rules for Yeni Saha / Sahayı Düzenle and Durumu Değiştir — the backend checks the same
 * (FR-23, FR-25). Owner: Hilana — [F1] #17.
 */
import { z } from 'zod'
import { FACILITY_STATUSES } from './api'
import { isAreaType, isSupportArea, type AreaType } from './area-types'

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

export const DEFAULT_HOURS = { opens_at: '08:00', closes_at: '23:00' }

/**
 * P3-Hi1 (#130): the area type is required; a support area (soyunma odası, duş, ortak alan) is
 * linked to one sport area, a sport area to none (the parent is then sent as `null`).
 */
export const facilityFormSchema = z
  .object({
    name: requiredText('Saha adı', 120),
    facility_type: requiredText('Saha türü', 60),
    area_type: z.string().refine(isAreaType, 'Alan türünü seçin.'),
    parent_facility_id: z.string(),
    qr_enabled: z.boolean(),
    surface_type: optionalText('Zemin tipi', 60),
    location: optionalText('Konum', 190),
    capacity,
    // P3-H1: an empty time means the default working hours.
    opens_at: z.string().transform((value) => value || DEFAULT_HOURS.opens_at),
    closes_at: z.string().transform((value) => value || DEFAULT_HOURS.closes_at),
  })
  .superRefine((values, context) => {
    if (values.closes_at <= values.opens_at) {
      context.addIssue({
        code: 'custom',
        path: ['closes_at'],
        message: 'Kapanış saati açılış saatinden sonra olmalıdır.',
      })
    }
    if (isSupportArea(values.area_type) && values.parent_facility_id === '') {
      context.addIssue({
        code: 'custom',
        path: ['parent_facility_id'],
        message: 'Destek alanının bağlı olduğu spor alanını seçin.',
      })
    }
  })
  .transform(({ area_type, parent_facility_id, qr_enabled, ...rest }) => ({
    ...rest,
    qr_enabled: qr_enabled && !isSupportArea(area_type), // P3-H4: only sport areas have a gate
    area_type: area_type as AreaType,
    parent_facility_id:
      isSupportArea(area_type) && parent_facility_id !== '' ? Number(parent_facility_id) : null,
  }))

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
