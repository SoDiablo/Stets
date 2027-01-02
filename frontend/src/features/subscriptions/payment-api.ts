/**
 * Payment status of a subscription (P3-L2, #126). No online payment: staff record that the member
 * paid at the desk. POST /subscriptions/{id}/mark-paid (Yönetici, Teknik Personel; others 403).
 */
import { api, type Page } from '../../shared/api/client'
import type {
  PaymentMethod,
  PaymentState,
  PaymentStatus,
  SubscriptionType,
} from '../../shared/labels/tr'
import type { SubscriptionDetailData, SubscriptionMoney, SubscriptionStatus } from './types'

export interface PaymentResult {
  subscription_id: number
  payment_status: PaymentStatus
  paid_at: string | null
  paid_marked_by: number | null
}

export const paymentApi = {
  markPaid: (subscriptionId: number) =>
    api.post<PaymentResult>(`/subscriptions/${subscriptionId}/mark-paid`),
}

/** Query-key prefix of every subscription list and detail (they all show the payment status). */
export const SUBSCRIPTION_QUERIES = ['subscriptions'] as const

export interface PaymentBody {
  amount: string
  method: PaymentMethod
  /** ISO 8601 with a zone; left out = now. */
  paid_at?: string
  note?: string
}

/** ODENMEDI: every open subscription that is not fully paid (the number on the dashboard). */
export type PaymentFilter = PaymentState | 'ODENMEDI'

export interface PaymentFilters {
  q: string
  state: PaymentFilter | ''
  plan_id: string
  starts_from: string
  starts_to: string
}
export const NO_PAYMENT_FILTERS: PaymentFilters = {
  q: '',
  state: '',
  plan_id: '',
  starts_from: '',
  starts_to: '',
}

/** One row of the Ödemeler page. */
export interface PaymentOverview extends SubscriptionMoney {
  subscription_id: number
  member_user_id: number
  member_name: string
  member_phone: string | null
  member_email: string
  subscription_type: SubscriptionType
  starts_on: string
  ends_on: string
  status: SubscriptionStatus
  /** Negative before the start. */
  days_since_start: number
  /** Only when late. */
  days_late: number | null
  last_paid_at: string | null
  last_method: PaymentMethod | null
}

export interface PaymentSummary {
  collected_today: string
  collected_month: string
  outstanding_total: string
  late_count: number
}

export const paymentKeys = {
  all: ['subscription-payments'] as const,
  list: (filters: PaymentFilters, page: number) =>
    ['subscription-payments', 'list', filters, page] as const,
  summary: ['subscription-payments', 'summary'] as const,
}

/** /subscriptions/{id}/payments and /subscription-payments (#175). Every action answers with the
 * subscription as it is afterwards. */
export const paymentsApi = {
  record: (subscriptionId: number, body: PaymentBody) =>
    api.post<SubscriptionDetailData>(`/subscriptions/${subscriptionId}/payments`, body),
  correct: (
    subscriptionId: number,
    paymentId: number,
    body: { correct_amount: string; reason: string },
  ) =>
    api.post<SubscriptionDetailData>(
      `/subscriptions/${subscriptionId}/payments/${paymentId}/correction`,
      body,
    ),
  list: (filters: PaymentFilters, page: number, signal?: AbortSignal) =>
    api.get<Page<PaymentOverview>>(
      '/subscription-payments',
      { ...filters, page, page_size: 20 },
      { signal },
    ),
  summary: (signal?: AbortSignal) =>
    api.get<PaymentSummary>('/subscription-payments/summary', undefined, { signal }),
}
