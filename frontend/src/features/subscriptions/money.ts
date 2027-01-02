/** Money and percentages as staff type them, and the price preview (#175). The server calculates
 * the price that is saved (backend subscriptions/pricing.py). */
import { formatMoney } from '../../shared/format'

/** "900", "900,50" or "1.250,50" → "1250.50"; null when it is not an amount. */
export function parseAmount(text: string): string | null {
  const plain = text.trim().replace(/\s*TL$/i, '')
  if (/^\d{1,3}(\.\d{3})+(,\d{1,2})?$/.test(plain)) {
    return plain.replaceAll('.', '').replace(',', '.')
  }
  return /^\d{1,8}([.,]\d{1,2})?$/.test(plain) ? plain.replace(',', '.') : null
}

/** "1000.00" → "1000", "450.50" → "450,50": an amount inside an input. */
export function amountText(value: string): string {
  return value.replace(/\.00$/, '').replace('.', ',')
}

/** One of the two is set, or none (the plan's price). Both as typed. */
export interface PriceRule {
  discount: string
  custom: string
}
export const PLAN_PRICE: PriceRule = { discount: '', custom: '' }

export const AMOUNT_ERROR = 'Tutarı örneğin 900 veya 1.250,50 biçiminde girin.'
export const PERCENT_ERROR = 'İndirim 0 ile 100 arasında olmalıdır.'

export function discountError(rule: PriceRule): string | undefined {
  if (rule.discount.trim() === '') return undefined
  const percent = parseAmount(rule.discount)
  return percent === null || Number(percent) > 100 ? PERCENT_ERROR : undefined
}

export function customError(rule: PriceRule): string | undefined {
  return rule.custom.trim() !== '' && parseAmount(rule.custom) === null ? AMOUNT_ERROR : undefined
}

/** What the member would pay; null while something typed is not valid. */
export function previewPrice(listPrice: string, rule: PriceRule): number | null {
  if (discountError(rule) || customError(rule)) return null
  if (rule.custom.trim() !== '') return Number(parseAmount(rule.custom))
  // Whole kuruş, rounded half up like the server.
  const kurus = Math.round(Number(listPrice) * 100)
  const hundredths = Math.round(Number(parseAmount(rule.discount) ?? 0) * 100)
  return Math.round((kurus * (10_000 - hundredths)) / 10_000) / 100
}

/** The two request fields of a rule; an empty one is null. */
export function ruleValues(rule: PriceRule): { discount: string | null; custom: string | null } {
  return {
    discount: rule.discount.trim() === '' ? null : parseAmount(rule.discount),
    custom: rule.custom.trim() === '' ? null : parseAmount(rule.custom),
  }
}

export function ruleOf(discount: string | null, custom: string | null): PriceRule {
  return {
    discount: discount === null ? '' : amountText(discount),
    custom: custom === null ? '' : amountText(custom),
  }
}

/** "%10" / "%12,5" */
export function percentText(value: string): string {
  return `%${amountText(value).replace(/(,\d)0$/, '$1')}`
}

/** "İndirimli fiyat" line: "1.000,00 TL yerine, %10 indirim"; null at the plan's own price. */
export function priceNote(item: {
  list_price: string | null
  discount_percent: string | null
  price: string | null
}): string | null {
  if (item.list_price === null || item.price === null) return null
  if (Number(item.price) === Number(item.list_price)) return null
  const from = `${formatMoney(item.list_price)} yerine`
  return item.discount_percent !== null
    ? `${from}, ${percentText(item.discount_percent)} indirim`
    : from
}
