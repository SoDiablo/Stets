/**
 * /subscription-plans (#175): the cards staff choose from. Yönetici and Teknik Personel; a plan is
 * never deleted, it becomes Pasif. Money is text with two decimals ("1000.00").
 */
import { api } from '../../shared/api/client'
import type { SubscriptionType } from '../../shared/labels/tr'

export type DurationKind = 'AYLIK' | 'SECILEN_TARIH'
export type AvailabilityKind = 'SURESIZ' | 'BIR_AY' | 'TARIH_ARALIGI'

export interface Plan {
  plan_id: number
  name: string
  subscription_type: SubscriptionType
  duration_kind: DurationKind
  package_hours: number | null
  price: string
  description: string | null
  is_active: boolean
  sort_order: number
  availability_kind: AvailabilityKind
  available_from: string | null
  available_until: string | null
  /** Active and inside its offer period today. */
  is_offered: boolean
}

export type PlanBody = Omit<Plan, 'plan_id' | 'is_active' | 'sort_order' | 'is_offered'>
/** Type and duration are fixed once the plan exists. */
export type PlanUpdateBody = Partial<
  Omit<PlanBody, 'subscription_type' | 'duration_kind'> & { is_active: boolean }
>

/** End date and list price, worked out by the server (month rule in one place). */
export interface Quote {
  starts_on: string
  ends_on: string
  days: number
  list_price: string
}

export const planKeys = {
  all: ['subscription-plans'] as const,
  list: (offered: boolean) => ['subscription-plans', 'list', offered] as const,
  quote: (planId: number, startsOn: string, endsOn: string) =>
    ['subscription-plans', 'quote', planId, startsOn, endsOn] as const,
}

export const plansApi = {
  list: (offered: boolean, signal?: AbortSignal) =>
    api.get<Plan[]>('/subscription-plans', { offered }, { signal }),
  create: (body: PlanBody) => api.post<Plan>('/subscription-plans', body),
  update: (planId: number, body: PlanUpdateBody) =>
    api.patch<Plan>(`/subscription-plans/${planId}`, body),
  reorder: (planIds: number[]) =>
    api.patch<Plan[]>('/subscription-plans/order', { plan_ids: planIds }),
  quote: (planId: number, startsOn: string, endsOn: string, signal?: AbortSignal) =>
    api.get<Quote>(
      `/subscription-plans/${planId}/quote`,
      { starts_on: startsOn, ends_on: endsOn },
      { signal },
    ),
}
