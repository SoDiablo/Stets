/**
 * Area closures (P3-Hi3, #132): `POST/GET /reservations/closures` (contract approved by Kusai).
 * Owner: Hilana (hilananassar). Yönetici and Teknik Personel only (the server checks it too).
 */
import { z } from 'zod'
import { api, type Page } from '../../shared/api/client'

export interface Closure {
  closure_id: number
  starts_at: string
  ends_at: string
  reason: string
  created_by_name: string
}

export interface ClosureBody {
  facility_id: number
  starts_at: string
  ends_at: string
  reason: string
}

export interface ClosureCreated {
  closure_id: number
  postponed_count: number
}

export const CLOSURE_PAGE_SIZE = 20

export const closureKeys = {
  all: ['closures'] as const,
  list: (facilityId: number, page: number) => ['closures', facilityId, page] as const,
}

export const closuresApi = {
  list: (facilityId: number, page: number, signal?: AbortSignal) =>
    api.get<Page<Closure>>(
      '/reservations/closures',
      { facility_id: facilityId, page, page_size: CLOSURE_PAGE_SIZE },
      { signal },
    ),
  create: (body: ClosureBody) => api.post<ClosureCreated>('/reservations/closures', body),
}

const TIME_ZONE = 'Europe/Istanbul'
const parts = new Intl.DateTimeFormat('en-US', {
  timeZone: TIME_ZONE,
  hourCycle: 'h23',
  year: 'numeric',
  month: '2-digit',
  day: '2-digit',
  hour: '2-digit',
  minute: '2-digit',
  second: '2-digit',
})

/** Minutes Istanbul is ahead of UTC at the given instant. */
function istanbulOffsetMinutes(instant: Date): number {
  const get = (type: string) =>
    Number(parts.formatToParts(instant).find((part) => part.type === type)?.value)
  const asUtc = Date.UTC(
    get('year'),
    get('month') - 1,
    get('day'),
    get('hour'),
    get('minute'),
    get('second'),
  )
  return Math.round((asUtc - instant.getTime()) / 60_000)
}

/**
 * A `datetime-local` value ("2027-01-12T12:00") read as Istanbul local time → ISO UTC
 * ("2027-01-12T09:00:00.000Z"), whatever the browser's own time zone is.
 */
export function istanbulLocalToIso(value: string): string {
  const [date, time] = value.split('T')
  const [year, month, day] = date.split('-').map(Number)
  const [hour, minute] = time.split(':').map(Number)
  const wallClockAsUtc = Date.UTC(year, month - 1, day, hour, minute)
  const offset = istanbulOffsetMinutes(new Date(wallClockAsUtc))
  return new Date(wallClockAsUtc - offset * 60_000).toISOString()
}

const LOCAL_DATETIME = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/
export const CLOSURE_REASON_MAX = 500

export const closureFormSchema = z
  .object({
    starts_at: z.string().regex(LOCAL_DATETIME, 'Başlangıç tarihini ve saatini seçin.'),
    ends_at: z.string().regex(LOCAL_DATETIME, 'Bitiş tarihini ve saatini seçin.'),
    reason: z
      .string()
      .trim()
      .min(1, 'Kapanış için gerekçe yazın.')
      .max(CLOSURE_REASON_MAX, `Gerekçe en fazla ${CLOSURE_REASON_MAX} karakter olabilir.`),
  })
  .superRefine((values, context) => {
    if (
      LOCAL_DATETIME.test(values.starts_at) &&
      LOCAL_DATETIME.test(values.ends_at) &&
      values.ends_at <= values.starts_at
    ) {
      context.addIssue({
        code: 'custom',
        path: ['ends_at'],
        message: 'Kapanış bitişi başlangıcından sonra olmalıdır.',
      })
    }
  })

export type ClosureFormInput = z.input<typeof closureFormSchema>
export type ClosureFormValues = z.output<typeof closureFormSchema>
