/** /reservations (P3-H1, #121): bookable areas, weekly hours, booking and the staff list. */
import { api, type Page } from '../../shared/api/client'
import type { ReservationStatus } from '../../shared/labels/tr'
import type { AreaType } from '../facilities/area-types'

export interface BookableArea {
  facility_id: number
  name: string
  area_type: AreaType
  location: string | null
  opens_at: string
  closes_at: string
}

export type SlotState = 'BOS' | 'DOLU' | 'KAPALI' | 'GECMIS'

export interface Slot {
  starts_at: string
  ends_at: string
  state: SlotState
}

export interface SlotTable {
  facility_id: number
  last_day: string
  days: { day: string; slots: Slot[] }[]
}

export interface ReservationBody {
  facility_id: number
  starts_at: string
  /** Staff only: the member the reservation is for. */
  member_user_id?: number
}

export interface Reservation {
  reservation_id: number
  facility_id: number
  facility_name: string
  member_user_id: number
  member_name: string
  created_by_name: string
  starts_at: string
  ends_at: string
  status: ReservationStatus
  status_reason: string | null
  is_fixed_hour: boolean
  /** AKTIF and not started yet. */
  can_cancel: boolean
}

export interface ReservationFilters {
  day: string
  facilityId: string
  status: ReservationStatus | ''
  page: number
}

export const PAGE_SIZE = 20

export const reservationKeys = {
  all: ['reservations'] as const,
  areas: ['reservations', 'areas'] as const,
  slots: (facilityId: number, start: string) =>
    ['reservations', 'slots', facilityId, start] as const,
  list: (filters: ReservationFilters) => ['reservations', 'list', filters] as const,
}

export const reservationsApi = {
  areas: (signal?: AbortSignal) =>
    api.get<BookableArea[]>('/reservations/areas', undefined, { signal }),
  /** Up to 7 days from `start`; today when empty. */
  slots: (facilityId: number, start: string, signal?: AbortSignal) =>
    api.get<SlotTable>(`/reservations/areas/${facilityId}/slots`, { start }, { signal }),
  create: (body: ReservationBody) => api.post<{ reservation_id: number }>('/reservations', body),
  cancel: (id: number) => api.post<{ credit_returned: boolean }>(`/reservations/${id}/cancel`, {}),
  list: ({ day, facilityId, status, page }: ReservationFilters, signal?: AbortSignal) =>
    api.get<Page<Reservation>>(
      '/reservations',
      { day, facility_id: facilityId, status, page, page_size: PAGE_SIZE },
      { signal },
    ),
}
