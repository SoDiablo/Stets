/**
 * Display formats (design reference §2.2): thousands separator ".", dates GG.AA.YYYY, times in
 * Europe/Istanbul. The API sends dates as YYYY-MM-DD and timestamps as ISO 8601 UTC ("…Z").
 */
const TIME_ZONE = 'Europe/Istanbul'

const numberFormat = new Intl.NumberFormat('tr-TR')
const dateTimeFormat = new Intl.DateTimeFormat('tr-TR', {
  timeZone: TIME_ZONE,
  day: '2-digit',
  month: '2-digit',
  year: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
})

/** 1250 → "1.250" */
export function formatNumber(value: number): string {
  return numberFormat.format(value)
}

const moneyFormat = new Intl.NumberFormat('tr-TR', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

/** "1000.00" (the API sends money as text) → "1.000,00 TL"; no line break before TL. */
export function formatMoney(value: string | number): string {
  return `${moneyFormat.format(Number(value)).replace('-', '−')}\u00a0TL`
}

const shortFormat = new Intl.NumberFormat('tr-TR', { maximumFractionDigits: 1 })
const UNITS: [number, string][] = [
  [1_000_000_000, 'Milyar'],
  [1_000_000, 'Milyon'],
  [1_000, 'Bin'],
]

/** "339 Bin TL", "1,2 Milyon TL": one decimal under 100 units. Cut, not rounded, so 999.999,00 TL
 * is not shown as a million. Amounts under 1.000 TL have no short form. */
export function formatMoneyShort(value: string | number): string {
  const amount = Math.abs(Number(value))
  const unit = UNITS.find(([size]) => amount >= size)
  if (!unit) return formatMoney(value)
  const [size, name] = unit
  const count =
    amount >= size * 100 ? Math.trunc(amount / size) : Math.trunc(amount / (size / 10)) / 10
  return `${Number(value) < 0 ? '−' : ''}${shortFormat.format(count)}\u00a0${name}\u00a0TL`
}

/** "0532 000 00 23" that never breaks onto two lines. */
export function formatPhone(value: string): string {
  return value.replaceAll(' ', '\u00a0')
}

/** "2026-12-08" → "08.12.2026" (calendar date; no time-zone shift). */
export function formatDate(value: string): string {
  const [year, month, day] = value.slice(0, 10).split('-')
  return `${day}.${month}.${year}`
}

/** "2026-12-08T09:15:00Z" → "08.12.2026 12:15" (Istanbul time). */
export function formatDateTime(value: string): string {
  return dateTimeFormat.format(new Date(value)).replace(',', '').replace(/\s+/, ' ')
}

/** "Ayşe Yılmaz" → "AY" (Turkish upper-case rules: i → İ). */
export function initials(fullName: string): string {
  return fullName
    .trim()
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0].toLocaleUpperCase('tr-TR'))
    .join('')
}

/** Today's calendar date in Europe/Istanbul as "YYYY-MM-DD" (the server's "today"). */
export function todayIso(now: Date = new Date()): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Istanbul' }).format(now)
}

/** BR-11 / FR-28: next date = last date + period, as a calendar date ("YYYY-MM-DD"). */
export function addDays(isoDate: string, days: number): string {
  const [year, month, day] = isoDate.split('-').map(Number)
  return new Date(Date.UTC(year, month - 1, day) + days * 86_400_000).toISOString().slice(0, 10)
}
