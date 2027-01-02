/** Price, notes, early closing and history of a subscription (#175). */
import { api, type Page } from '../../shared/api/client'
import type { SubscriptionDetailData } from './types'

export interface PriceUpdateBody {
  discount_percent?: string | null
  custom_price?: string | null
  renewal_discount_percent?: string | null
  renewal_price?: string | null
  price_reason?: string
}

export type HistoryKind = 'ODEME' | 'SAAT' | 'NOT' | 'DEGISIKLIK'

export interface HistoryEvent {
  at: string
  kind: HistoryKind
  text: string
  /** null: the system, and always null for the member. */
  actor: string | null
  subscription_id: number | null
  subscription_name: string | null
}

/** Whose timeline: one subscription, one member, or the logged-in member's own. */
export type HistoryScope = { subscription_id: number } | { member_user_id: number } | 'me'

export const HISTORY_PAGE_SIZE = 10

/** Under ['subscriptions'], so every action on a subscription refreshes it. */
export const historyKey = (scope: HistoryScope, kind: HistoryKind | '', page: number) =>
  ['subscriptions', 'history', scope, kind, page] as const

export const manageApi = {
  updatePrice: (id: number, body: PriceUpdateBody) =>
    api.patch<SubscriptionDetailData>(`/subscriptions/${id}/price`, body),
  addNote: (id: number, note: string) =>
    api.post<SubscriptionDetailData>(`/subscriptions/${id}/notes`, { note }),
  close: (id: number, reason: string) =>
    api.post<SubscriptionDetailData>(`/subscriptions/${id}/close`, { reason }),
  history: (scope: HistoryScope, kind: HistoryKind | '', page: number, signal?: AbortSignal) =>
    api.get<Page<HistoryEvent>>(
      scope === 'me' ? '/me/subscription-history' : '/subscription-history',
      { ...(scope === 'me' ? {} : scope), kind, page, page_size: HISTORY_PAGE_SIZE },
      { signal },
    ),
}
