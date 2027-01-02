/** Turkish labels of the subscription screen (kept here; shared/labels/tr.ts is shared). */
import { formatDate } from '../../shared/format'
import { subscriptionTypeLabel } from '../../shared/labels/tr'
import type { Tone } from '../../shared/ui/tone'
import type {
  CreditMovementType,
  CreditPool,
  SubscriptionListItem,
  SubscriptionPeriod,
  SubscriptionStatus,
} from './types'

export const periodLabel: Record<SubscriptionPeriod, string> = {
  BASLAMADI: 'Başlamadı',
  GECERLI: 'Geçerli',
  EK_SURE: 'Ek süre',
  BITTI: 'Süresi doldu',
}
export const periodTone: Record<SubscriptionPeriod, Tone> = {
  BASLAMADI: 'info',
  GECERLI: 'success',
  EK_SURE: 'warning',
  BITTI: 'danger',
}

/**
 * One badge for the state staff need: "Kapandı" once closed, otherwise where the dates stand
 * (a subscription past its grace period shows "Süresi doldu" until the closing job runs).
 */
export function stateBadge(item: Pick<SubscriptionListItem, 'status' | 'period'>): {
  label: string
  tone: Tone
} {
  if (item.status === 'KAPANDI') {
    return { label: subscriptionStatusLabel.KAPANDI, tone: subscriptionStatusTone.KAPANDI }
  }
  return { label: periodLabel[item.period], tone: periodTone[item.period] }
}

export const subscriptionStatusLabel: Record<SubscriptionStatus, string> = {
  AKTIF: 'Aktif',
  KAPANDI: 'Kapandı',
}
export const subscriptionStatusTone: Record<SubscriptionStatus, Tone> = {
  AKTIF: 'success',
  KAPANDI: 'neutral',
}

export const creditMovementLabel: Record<CreditMovementType, string> = {
  PAKET: 'Paket saati tanımlandı',
  KULLANIM: 'Randevuda kullanıldı',
  IADE: 'İptalde iade edildi',
  TELAFI: 'Telafi hakkı eklendi',
}

export const creditPoolLabel: Record<CreditPool, string> = {
  PAKET: 'Paket',
  TELAFI: 'Telafi',
}

/** 0 = Monday, like the backend's `fixed_weekday`. */
export const WEEKDAYS = [
  'Pazartesi',
  'Salı',
  'Çarşamba',
  'Perşembe',
  'Cuma',
  'Cumartesi',
  'Pazar',
] as const

/** "Her Salı 21:00" */
export function fixedSlotText(weekday: number, startTime: string): string {
  return `Her ${WEEKDAYS[weekday]} ${startTime.slice(0, 5)}`
}

/** "Paket, 04.01.2027 – 03.02.2027": what a payment is for (P3-L2 confirmation). */
export function paymentSummary(
  item: Pick<SubscriptionListItem, 'subscription_type' | 'starts_on' | 'ends_on'>,
): string {
  return `${subscriptionTypeLabel[item.subscription_type]}, ${formatDate(item.starts_on)} – ${formatDate(item.ends_on)}`
}

/** The plan's name; an old subscription without a plan shows its type. */
export function planTitle(
  item: Pick<SubscriptionListItem, 'plan_name' | 'subscription_type'>,
): string {
  return item.plan_name ?? subscriptionTypeLabel[item.subscription_type]
}

/** +8 / −1 (real minus sign). */
export function signedHours(hours: number): string {
  return hours > 0 ? `+${hours}` : `−${Math.abs(hours)}`
}
