/**
 * Form rules for "Arıza Bildirimi Oluştur" — the backend checks the same (FR-33).
 * Owner: Hilana — [F5] #21.
 *
 * One select holds both kinds of target ("SAHA:3" or "EKIPMAN:9"), so a fault can never point at
 * two targets; the affected quantity is required for equipment only.
 */
import { z } from 'zod'
import { FAULT_SEVERITIES, type FaultBody, type FaultSeverity, type RoomFaultDegree } from './api'

export const faultFormSchema = z
  .object({
    target: z
      .string()
      .refine((value) => /^(SAHA|EKIPMAN):\d+$/.test(value), 'Ekipman veya saha seçin.'),
    description: z
      .string()
      .trim()
      .min(1, 'Arıza açıklamasını yazın.')
      .max(1000, 'Açıklama en fazla 1000 karakter olabilir.'),
    severity: z
      .string()
      .refine(
        (value) => (FAULT_SEVERITIES as readonly string[]).includes(value),
        'Önceliği seçin.',
      ),
    affected_qty: z.string().trim(),
    // P3-Hi4 (#133): required only for a changing room; the form checks that (it knows the target).
    room_fault_degree: z.string(),
  })
  .superRefine((values, context) => {
    if (!values.target.startsWith('EKIPMAN:')) return
    if (!/^\d+$/.test(values.affected_qty) || Number(values.affected_qty) < 1) {
      context.addIssue({
        code: 'custom',
        path: ['affected_qty'],
        message: 'Ekipman arızasında etkilenen miktar zorunludur (en az 1).',
      })
    }
  })

export type FaultFormInput = z.input<typeof faultFormSchema>
export type FaultFormValues = z.output<typeof faultFormSchema>

/** `forRoom`: the target is a changing room, so the degree is sent (P3-Hi4). */
export function toFaultBody(values: FaultFormValues, forRoom = false): FaultBody {
  const [kind, id] = values.target.split(':')
  const body: FaultBody = {
    description: values.description,
    severity: values.severity as FaultSeverity,
  }
  if (kind === 'SAHA') {
    body.facility_id = Number(id)
    if (forRoom && values.room_fault_degree) {
      body.room_fault_degree = values.room_fault_degree as RoomFaultDegree
    }
  } else {
    body.equipment_id = Number(id)
    body.affected_qty = Number(values.affected_qty)
  }
  return body
}
