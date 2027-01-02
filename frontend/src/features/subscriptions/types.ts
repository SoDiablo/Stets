/**
 * Abonelikler (P3-L1, #125). Owner: Lina.
 *
 * Shapes of the staff API (backend/app/modules/subscriptions/schemas.py: SubscriptionOut,
 * SubscriptionDetailOut, CreditMovementOut, SubscriptionCreate). Dates are `YYYY-MM-DD`,
 * timestamps ISO 8601 UTC ("…Z").
 */
import type { PaymentStatus, SubscriptionType } from '../../shared/labels/tr'

export type { PaymentStatus, SubscriptionType }

export type SubscriptionStatus = 'AKTIF' | 'KAPANDI'
export type CreditMovementType = 'KULLANIM' | 'IADE' | 'TELAFI' | 'PAKET'
export type CreditPool = 'PAKET' | 'TELAFI'
/**
 * Where the dates stand today (backend subscriptions/periods.py), independent of `status`:
 * BITTI with status AKTIF = past the grace period, waiting for the daily closing job (P3-L3).
 */
export type SubscriptionPeriod = 'BASLAMADI' | 'GECERLI' | 'EK_SURE' | 'BITTI'

export interface SubscriptionListItem {
  subscription_id: number
  member_user_id: number
  member_name: string
  member_email: string
  subscription_type: SubscriptionType
  /** SABIT_SAAT: the area id (the subscriptions API may not read facility names). */
  facility_id: number | null
  starts_on: string
  ends_on: string
  grace_days: number
  grace_ends_on: string
  period: SubscriptionPeriod
  /** PAKET only. */
  package_hours: number | null
  /** PAKET only: balance of the package's credit movements. */
  remaining_hours: number | null
  /** SABIT_SAAT only; 0 = Monday. */
  fixed_weekday: number | null
  /** SABIT_SAAT only; local time "HH:MM:SS". */
  fixed_start_time: string | null
  payment_status: PaymentStatus
  /** When staff marked it paid (P3-L2); null while the payment is pending. */
  paid_at: string | null
  status: SubscriptionStatus
  created_at: string
  created_by_name: string
}

export interface CreditMovementRow {
  movement_id: number
  movement_type: CreditMovementType
  pool: CreditPool
  /** Negative for KULLANIM, positive otherwise. */
  hours: number
  reservation_id: number | null
  note: string | null
  created_at: string
  /** null: written by the system. */
  created_by_name: string | null
}

export interface SubscriptionDetailData extends SubscriptionListItem {
  /** The member's make-up (TELAFI) balance: on the account, not on the subscription. */
  member_makeup_hours: number
  /** Who marked it paid (P3-L2); null while the payment is pending. */
  paid_marked_by_name: string | null
  /** The package's movements, newest first. */
  movements: CreditMovementRow[]
}

export interface SubscriptionFilters {
  /** Member name or e-mail. */
  q: string
  type: SubscriptionType | ''
  status: SubscriptionStatus | ''
  /** Payment status (P3-L2). */
  payment: PaymentStatus | ''
}

export const EMPTY_FILTERS: SubscriptionFilters = { q: '', type: '', status: '', payment: '' }

/** One member a subscription can be defined for (active Üye accounts). */
export interface MemberOption {
  user_id: number
  full_name: string
  email: string
}

export interface FacilityOption {
  facility_id: number
  name: string
}

/** Body of POST /subscriptions: SINIRSIZ or PAKET only (backend SubscriptionCreate). */
export type SubscriptionCreateBody =
  | {
      member_user_id: number
      subscription_type: 'SINIRSIZ'
      starts_on: string
      ends_on: string
    }
  | {
      member_user_id: number
      subscription_type: 'PAKET'
      starts_on: string
      ends_on: string
      package_hours: number
    }

/** Body of POST /reservations/fixed-subscriptions (backend FixedSubscriptionCreate). */
export interface FixedSubscriptionBody {
  member_user_id: number
  facility_id: number
  starts_on: string
  ends_on: string
  /** 0 = Monday. */
  fixed_weekday: number
  /** Local "HH:00:00". */
  fixed_start_time: string
}

/** The preview needs no member (backend FixedSlotPeriod). */
export type FixedSlotPeriodBody = Omit<FixedSubscriptionBody, 'member_user_id'>

/** One week of the fixed-hour preview. */
export interface SlotCheck {
  /** Local date "YYYY-MM-DD". */
  day: string
  starts_at: string
  ends_at: string
  /** Turkish reason the hour cannot be booked; null when it can. */
  problem: string | null
}

export interface FixedSubscriptionCreated {
  subscription_id: number
  reservation_count: number
}

/** Remote data handed to a list or detail view. */
export type RemoteData<T> =
  | { state: 'pending' }
  | { state: 'error'; message?: string; onRetry: () => void }
  | { state: 'success'; data: T; refreshing?: boolean }
