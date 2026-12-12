/**
 * Form rules for Stok Girişi / Stok Çıkışı / Stok Düzeltme - the backend checks the same
 * (FR-08, FR-10, BR-01, D-04, D-12, P-07). The backend stays the final judge: the stock shown in
 * the form may be old when someone else moved stock meanwhile (409 BR-01 is shown then).
 * Owner: Lina (Linassar) - [L4] #12.
 */
import { z } from 'zod'
import { formatNumber } from '../../shared/format'
import type { Equipment, ManualMovementType, MovementDirection, StockMovement } from './api'

const tidy = (value: string) => value.trim().replace(/\s+/g, ' ')

export interface MovementFormInput {
  quantity: string
  direction: MovementDirection | ''
  note: string
}

export interface MovementFormValues {
  quantity: number
  direction: MovementDirection | null
  note: string | null
}

/** Change of the usable stock (D-04): + entry, - exit, ± correction. */
export function stockChange(
  type: ManualMovementType,
  quantity: number,
  direction: MovementDirection | null,
): number {
  if (type === 'GIRIS') return quantity
  if (type === 'CIKIS') return -quantity
  return direction === 'EKSI' ? -quantity : quantity
}

/**
 * Quantity with the sign of its effect on the usable stock (D-04): "+12", "−3", or "2" for
 * Arıza and Hurda, which change the faulty stock.
 */
export function signedQuantity(movement: StockMovement): string {
  const amount = formatNumber(movement.quantity)
  switch (movement.movement_type) {
    case 'GIRIS':
    case 'IADE':
    case 'ONARIM':
      return `+${amount}`
    case 'CIKIS':
    case 'ZIMMET':
      return `−${amount}`
    case 'DUZELTME':
      return movement.direction === 'EKSI' ? `−${amount}` : `+${amount}`
    default:
      return amount
  }
}

export function movementFormSchema(type: ManualMovementType, equipment: Equipment) {
  const correction = type === 'DUZELTME'
  return z
    .object({
      quantity: z
        .string()
        .trim()
        .refine((value) => value !== '', 'Miktar zorunludur.')
        .refine(
          (value) => value === '' || (/^\d+$/.test(value) && Number(value) > 0),
          'Miktar 1 veya daha büyük tam sayı olmalıdır.',
        )
        .transform(Number),
      direction: z.enum(['', 'ARTI', 'EKSI']),
      note: z
        .string()
        .transform(tidy)
        .pipe(z.string().max(500, 'Açıklama en fazla 500 karakter olabilir.')),
    })
    .superRefine((values, ctx) => {
      if (correction && values.direction === '') {
        ctx.addIssue({
          code: 'custom',
          path: ['direction'],
          message: 'Düzeltme için yön seçin (artır veya azalt).',
        })
      }
      // P-07: a correction always explains itself.
      if (correction && values.note === '') {
        ctx.addIssue({
          code: 'custom',
          path: ['note'],
          message: 'Düzeltme için açıklama zorunludur.',
        })
      }
      if (!Number.isInteger(values.quantity) || values.quantity <= 0) return
      const after =
        equipment.stock_qty +
        stockChange(type, values.quantity, values.direction === '' ? null : values.direction)
      if (after < 0) {
        ctx.addIssue({
          code: 'custom',
          path: ['quantity'],
          message: `Mevcut stoktan fazla çıkış yapılamaz. Mevcut stok: ${formatNumber(equipment.stock_qty)} ${equipment.unit}.`,
        })
      } else if (equipment.track_type === 'SERINO' && after > 1) {
        ctx.addIssue({
          code: 'custom',
          path: ['quantity'],
          message: 'Seri numaralı üründe stok 0 veya 1 olabilir.',
        })
      }
    })
    .transform((values): MovementFormValues => ({
      quantity: values.quantity,
      direction: correction && values.direction !== '' ? values.direction : null,
      note: values.note || null,
    }))
}
