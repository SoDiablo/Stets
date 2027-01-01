/**
 * Payment status of a subscription (P3-L2, #126). No online payment: staff record that the member
 * paid at the desk. POST /subscriptions/{id}/mark-paid (Yönetici, Teknik Personel; others 403).
 */
import { api } from '../../shared/api/client'
import type { PaymentStatus } from '../../shared/labels/tr'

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
