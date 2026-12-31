/**
 * /subscriptions (P3-L1, #125): staff list, detail and creation (Yönetici, Teknik Personel).
 * Backend: backend/app/modules/subscriptions/pending_router.py — not mounted until it is
 * registered in app/main.py (Kusai); until then these calls answer 404.
 */
import { api, type Page } from '../../shared/api/client'
import type {
  SubscriptionCreateBody,
  SubscriptionDetailData,
  SubscriptionFilters,
  SubscriptionListItem,
} from './types'

export const PAGE_SIZE = 20

export const subscriptionKeys = {
  all: ['subscriptions'] as const,
  list: (filters: SubscriptionFilters, page: number) =>
    ['subscriptions', 'list', filters, page] as const,
  detail: (id: number) => ['subscriptions', 'detail', id] as const,
}

export const subscriptionsApi = {
  list: ({ q, type, status }: SubscriptionFilters, page: number, signal?: AbortSignal) =>
    api.get<Page<SubscriptionListItem>>(
      '/subscriptions',
      {
        q: q || undefined,
        subscription_type: type || undefined,
        status: status || undefined,
        page,
        page_size: PAGE_SIZE,
      },
      { signal },
    ),
  get: (id: number, signal?: AbortSignal) =>
    api.get<SubscriptionDetailData>(`/subscriptions/${id}`, undefined, { signal }),
  create: (body: SubscriptionCreateBody) =>
    api.post<SubscriptionDetailData>('/subscriptions', body),
}
