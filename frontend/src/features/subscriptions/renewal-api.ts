/**
 * The renewal (P3-L3, #127): POST /subscriptions/{id}/renewal (Üye: own subscription; Yönetici and
 * Teknik Personel: any member's). The new period starts as "Ödeme bekleniyor".
 */
import { api } from '../../shared/api/client'
import { addDays, todayIso } from '../../shared/format'
import type { PaymentStatus, SubscriptionType } from '../../shared/labels/tr'
import type { SubscriptionDetailData } from './types'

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

/** RENEWAL_OPENS_DAYS of the server. */
const OPENS_DAYS = 5

export const renewalOpensOn = (item: SubscriptionDetailData) => addDays(item.ends_on, -OPENS_DAYS)

/** From 5 days before the end until the last grace day, once. */
export function canRenew(item: SubscriptionDetailData, today = todayIso()): boolean {
  return (
    item.status === 'AKTIF' &&
    !item.renewal_requested &&
    today >= renewalOpensOn(item) &&
    today <= item.grace_ends_on
  )
}
