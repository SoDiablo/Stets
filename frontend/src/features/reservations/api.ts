/** /reservations (P3-H1, #121): bookable areas, weekly hours, booking and the staff list. */
import { api, type Page } from '../../shared/api/client'
import type {
  EquipmentRequestStatus,
  ReservationStatus,
  SubscriptionType,
} from '../../shared/labels/tr'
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
  equipment?: { equipment_id: number; quantity: number }[]
  /** To Depo; only together with equipment. */
  equipment_note?: string
}

export interface ReservationCreated {
  reservation_id: number
  equipment: { equipment_id: number; status: EquipmentRequestStatus }[]
}

/** What a booking may ask for, with the most units of each product. */
export interface EquipmentOption {
  equipment_id: number
  name: string
  unit: string
  max_qty: number
}

/** The member card of the staff booking form. */
export interface MemberBookingInfo {
  user_id: number
  full_name: string
  email: string
  phone: string | null
  is_active: boolean
  has_overdue_assignment: boolean
  has_open_assignment_exception: boolean
  subscriptions: {
    subscription_id: number
    subscription_type: SubscriptionType
    ends_on: string
    /** Package subscriptions only. */
    remaining_hours: number | null
  }[]
  makeup_hours: number
}

export interface EquipmentLimit {
  area_type: AreaType
  equipment_id: number
  equipment_name: string
  unit: string
  max_qty: number
}

export interface EquipmentRequestRow {
  request_id: number
  facility_name: string
  member_name: string
  starts_at: string
  ends_at: string
  equipment_name: string
  unit: string
  requested_qty: number
  /** Set when Depo changed the quantity. */
  approved_qty: number | null
  note: string | null
  status: EquipmentRequestStatus
  max_qty: number
  /** Stock this request can use; includes what it already holds. */
  available_qty: number
  can_approve: boolean
  can_reject: boolean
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
  /** Also the days after `day`. */
  andLater: boolean
  facilityId: string
  /** GECERLI: without cancelled and postponed ones (the number on the dashboard). */
  status: ReservationStatus | 'GECERLI' | ''
  page: number
}

export const PAGE_SIZE = 20

export const reservationKeys = {
  all: ['reservations'] as const,
  areas: ['reservations', 'areas'] as const,
  slots: (facilityId: number, start: string) =>
    ['reservations', 'slots', facilityId, start] as const,
  list: (filters: ReservationFilters) => ['reservations', 'list', filters] as const,
  equipment: (facilityId: number) => ['reservations', 'equipment', facilityId] as const,
  member: (userId: number) => ['reservations', 'member', userId] as const,
  equipmentLimits: ['reservations', 'equipment-limits'] as const,
  equipmentRequests: (openOnly: boolean, page: number) =>
    ['reservations', 'equipment-requests', openOnly, page] as const,
}

export const reservationsApi = {
  areas: (signal?: AbortSignal) =>
    api.get<BookableArea[]>('/reservations/areas', undefined, { signal }),
  /** Up to 7 days from `start`; today when empty. */
  slots: (facilityId: number, start: string, signal?: AbortSignal) =>
    api.get<SlotTable>(`/reservations/areas/${facilityId}/slots`, { start }, { signal }),
  equipment: (facilityId: number, signal?: AbortSignal) =>
    api.get<EquipmentOption[]>(`/reservations/areas/${facilityId}/equipment`, undefined, {
      signal,
    }),
  member: (userId: number, signal?: AbortSignal) =>
    api.get<MemberBookingInfo>(`/reservations/members/${userId}`, undefined, { signal }),
  create: (body: ReservationBody) => api.post<ReservationCreated>('/reservations', body),
  cancel: (id: number) => api.post<{ credit_returned: boolean }>(`/reservations/${id}/cancel`, {}),
  list: ({ day, andLater, facilityId, status, page }: ReservationFilters, signal?: AbortSignal) =>
    api.get<Page<Reservation>>(
      '/reservations',
      {
        day,
        and_later: (day && andLater) || undefined,
        facility_id: facilityId,
        ...(status === 'GECERLI' ? { valid_only: true } : { status }),
        page,
        page_size: PAGE_SIZE,
      },
      { signal },
    ),
}

/** Depo screen (P3-H3, #123). */
export const equipmentRequestsApi = {
  list: (openOnly: boolean, page: number, signal?: AbortSignal) =>
    api.get<Page<EquipmentRequestRow>>(
      '/reservations/equipment-requests',
      { open_only: openOnly, page, page_size: PAGE_SIZE },
      { signal },
    ),
  approve: (id: number, quantity: number) =>
    api.post<void>(`/reservations/equipment-requests/${id}/approve`, { quantity }),
  reject: (id: number, reason: string) =>
    api.post<void>(`/reservations/equipment-requests/${id}/reject`, { reason }),
}

export const equipmentLimitsApi = {
  list: (signal?: AbortSignal) =>
    api.get<EquipmentLimit[]>('/reservations/equipment-limits', undefined, { signal }),
  save: (body: Pick<EquipmentLimit, 'area_type' | 'equipment_id' | 'max_qty'>) =>
    api.post<EquipmentLimit>('/reservations/equipment-limits', body),
}
