/**
 * The member's renewal request (P3-L3, #127): POST /subscriptions/{id}/renewal (Üye, own
 * subscription only). The new period starts as "Ödeme bekleniyor".
 */
import { api } from '../../shared/api/client'
import type { PaymentStatus, SubscriptionType } from '../../shared/labels/tr'

export interface RenewalResult {
  subscription_id: number
  renews_subscription_id: number
  subscription_type: SubscriptionType
  starts_on: string
  ends_on: string
  package_hours: number | null
  payment_status: PaymentStatus
}

export const renewalApi = {
  request: (subscriptionId: number) =>
    api.post<RenewalResult>(`/subscriptions/${subscriptionId}/renewal`),
}

/** Query-key prefix of the member panel (/me/...), refreshed after a request. */
export const MEMBER_QUERIES = ['me'] as const
