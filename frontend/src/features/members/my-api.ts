/** /me (P3-K2): the logged-in member's own reservations and subscriptions. */
import { api } from '../../shared/api/client'
import type {
  PaymentMethod,
  EquipmentRequestStatus,
  PaymentStatus,
  ReservationStatus,
  SubscriptionType,
} from '../../shared/labels/tr'
import type { SubscriptionMoney } from '../subscriptions/types'

export interface EquipmentRequest {
  equipment_name: string
  requested_qty: number
  approved_qty: number | null
  status: EquipmentRequestStatus
}

export interface MyReservation {
  reservation_id: number
  facility_name: string
  starts_at: string
  ends_at: string
  status: ReservationStatus
  status_reason: string | null
  can_cancel: boolean
  free_cancel_until: string
  equipment: EquipmentRequest[]
}

export interface MyReservations {
  upcoming: MyReservation[]
  past: MyReservation[]
}

export interface MySubscription extends SubscriptionMoney {
  subscription_id: number
  subscription_type: SubscriptionType
  facility_name: string | null
  starts_on: string
  ends_on: string
  /** Negative in the grace period. */
  days_left: number
  grace_ends_on: string
  package_hours: number | null
  remaining_hours: number | null
  /** 0 = Monday. */
  fixed_weekday: number | null
  fixed_start_time: string | null
  payment_status: PaymentStatus
  renewal_requested: boolean
  /** False: a period still ahead (renewed or sold in advance). */
  has_started: boolean
  /** What a renewal would open. */
  next_period: { starts_on: string; ends_on: string; price: string | null }
  /** Newest first. */
  payments: { paid_at: string; amount: string; method: PaymentMethod }[]
}

export interface MySubscriptions {
  subscriptions: MySubscription[]
  makeup_hours: number
}

export const myKeys = {
  reservations: ['me', 'reservations'] as const,
  subscriptions: ['me', 'subscriptions'] as const,
}

export const myApi = {
  reservations: (signal?: AbortSignal) =>
    api.get<MyReservations>('/me/reservations', undefined, { signal }),
  cancel: (reservationId: number) =>
    api.post<{ credit_returned: boolean }>(`/me/reservations/${reservationId}/cancel`),
  subscriptions: (signal?: AbortSignal) =>
    api.get<MySubscriptions>('/me/subscriptions', undefined, { signal }),
}
