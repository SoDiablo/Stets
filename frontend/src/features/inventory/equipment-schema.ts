/**
 * Form rules for Yeni Ürün Ekle / Ürünü Düzenle - the backend checks the same (FR-06, BR-02,
 * BR-05, D-12). Whether a serial number is already used is decided only by the backend (409).
 * Owner: Lina (Linassar) - [L3] #11.
 */
import { z } from 'zod'
import { SERIAL_UNIT } from './api'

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

/** A whole number, 0 or more (BR-02 for the minimum stock). */
const wholeNumber = (label: string) =>
  z
    .string()
    .trim()
    .refine((value) => value !== '', `${label} zorunludur.`)
    .refine(
      (value) => value === '' || /^\d+$/.test(value),
      `${label} 0 veya daha büyük tam sayı olmalıdır.`,
    )
    .transform(Number)

const categoryId = z
  .string()
  .refine((value) => value !== '', 'Kategori seçin.')
  .transform(Number)

const shared = {
  name: requiredText('Ürün adı', 120),
  category_id: categoryId,
  unit: requiredText('Birim', 20),
  min_stock: wholeNumber('Minimum stok'),
}

export const equipmentCreateSchema = z
  .object({
    ...shared,
    track_type: z.enum(['SAYIMLI', 'SERINO']),
    serial_no: z
      .string()
      .transform(tidy)
      .pipe(z.string().max(80, 'Seri numarası en fazla 80 karakter olabilir.')),
    initial_qty: wholeNumber('Başlangıç miktarı'),
  })
  .superRefine((values, ctx) => {
    if (values.track_type !== 'SERINO') return
    // D-12: one row per serial-numbered unit.
    if (values.serial_no === '') {
      ctx.addIssue({
        code: 'custom',
        path: ['serial_no'],
        message: 'Seri numaralı ürün için seri numarası zorunludur.',
      })
    }
    if (values.unit !== SERIAL_UNIT) {
      ctx.addIssue({
        code: 'custom',
        path: ['unit'],
        message: 'Seri numaralı ürünün birimi "adet" olmalıdır.',
      })
    }
    if (values.initial_qty > 1) {
      ctx.addIssue({
        code: 'custom',
        path: ['initial_qty'],
        message: 'Seri numaralı ürünün başlangıç miktarı 0 veya 1 olabilir.',
      })
    }
  })
  // A counted product has no serial number (the field is hidden for it).
  .transform((values) => ({
    ...values,
    serial_no: values.track_type === 'SERINO' ? values.serial_no : null,
  }))

export type EquipmentCreateInput = z.input<typeof equipmentCreateSchema>
export type EquipmentCreateValues = z.output<typeof equipmentCreateSchema>

/** Editing never touches stock, track type or serial number (FR-06, D-12). */
export const equipmentUpdateSchema = z.object(shared)

export type EquipmentUpdateInput = z.input<typeof equipmentUpdateSchema>
export type EquipmentUpdateValues = z.output<typeof equipmentUpdateSchema>
