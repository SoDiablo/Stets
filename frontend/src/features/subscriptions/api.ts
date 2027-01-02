/**
 * /subscriptions (P3-L1, #125): staff list, detail and creation (Yönetici, Teknik Personel).
 * Fixed-hour subscriptions are opened with their reservations on the reservations side:
 * /reservations/fixed-subscriptions (backend reservations/fixed_slots.py).
 */
import { api, type Page } from '../../shared/api/client'
import type {
  FixedSlotPeriodBody,
  FixedSubscriptionBody,
  FixedSubscriptionCreated,
  SlotCheck,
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
  preview: (body: FixedSlotPeriodBody) => ['subscriptions', 'fixed-preview', body] as const,
}

export const subscriptionsApi = {
  list: ({ q, type, status, payment }: SubscriptionFilters, page: number, signal?: AbortSignal) =>
    api.get<Page<SubscriptionListItem>>(
      '/subscriptions',
      {
        q: q || undefined,
        subscription_type: type || undefined,
        status: status || undefined,
        payment_status: payment || undefined,
        page,
        page_size: PAGE_SIZE,
      },
      { signal },
    ),
  get: (id: number, signal?: AbortSignal) =>
    api.get<SubscriptionDetailData>(`/subscriptions/${id}`, undefined, { signal }),
  create: (body: SubscriptionCreateBody) =>
    api.post<SubscriptionDetailData>('/subscriptions', body),
  previewFixed: (body: FixedSlotPeriodBody) =>
    api.post<SlotCheck[]>('/reservations/fixed-subscriptions/preview', body),
  createFixed: (body: FixedSubscriptionBody) =>
    api.post<FixedSubscriptionCreated>('/reservations/fixed-subscriptions', body),
}
