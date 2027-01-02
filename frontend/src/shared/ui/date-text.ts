/**
 * What a person types in a date or time field (GG.AA.YYYY, SS:DD) and the value behind it
 * ("YYYY-MM-DD", "YYYY-MM-DDTHH:mm", "HH:mm"), independent of the browser's language.
 */
export type DateKind = 'date' | 'datetime' | 'time'

const SHAPE: Record<DateKind, { sizes: number[]; separators: string[] }> = {
  date: { sizes: [2, 2, 4], separators: ['.', '.'] },
  datetime: { sizes: [2, 2, 4, 2, 2], separators: ['.', '.', ' ', ':'] },
  time: { sizes: [2, 2], separators: [':'] },
}

export const PLACEHOLDER: Record<DateKind, string> = {
  date: 'GG.AA.YYYY',
  datetime: 'GG.AA.YYYY SS:DD',
  time: 'SS:DD',
}

const pad = (value: number | string) => String(value).padStart(2, '0')

/** "2027-01-05T21:00" → "05.01.2027 21:00"; seconds are dropped; anything else stays as it is. */
export function toText(value: string): string {
  const iso = /^(\d{4})-(\d{2})-(\d{2})(?:T(\d{2}:\d{2}))?/.exec(value)
  if (!iso) return value.slice(0, 5)
  const [, year, month, day, time] = iso
  return `${day}.${month}.${year}${time ? ` ${time}` : ''}`
}

/**
 * Keeps the digits and puts the separators in; a separator typed early pads the part before it
 * ("5." → "05."). While deleting no separator is added, so Backspace can pass over it.
 */
export function mask(raw: string, kind: DateKind, deleting = false): string {
  if (/^\d{4}-\d{2}-\d{2}/.test(raw)) return toText(raw) // a pasted ISO date
  const { sizes, separators } = SHAPE[kind]
  const parts = ['']
  for (const char of raw) {
    const last = parts.length - 1
    if (/\d/.test(char)) {
      if (parts[last].length < sizes[last]) parts[last] += char
      else if (last < sizes.length - 1) parts.push(char)
    } else if (parts[last] && last < sizes.length - 1) {
      if (sizes[last] === 2) parts[last] = pad(parts[last])
      if (parts[last].length === sizes[last]) parts.push('')
    }
  }
  const last = parts.length - 1
  if (!deleting && last < sizes.length - 1 && parts[last].length === sizes[last]) parts.push('')
  return parts.reduce((text, part, index) => text + (separators[index - 1] ?? '') + part)
}

/** On leaving the field: "21" → "21:00", "9" → "09:00", "05.01.27" → "05.01.2027". */
export function complete(text: string, kind: DateKind): string {
  if (kind === 'time') {
    const hour = /^(\d{1,2}):?$/.exec(text)
    return hour ? `${pad(hour[1])}:00` : text
  }
  return text.replace(/^(\d{2}\.\d{2}\.)(\d{2})$/, '$120$2')
}

export interface Limits {
  min?: string
  max?: string
  /** Seconds between two allowed times (time fields), e.g. 3600 for whole hours. */
  step?: number
}

/**
 * The value behind the text and what is wrong with it, in Turkish. The value is '' only when the
 * text is no date at all; outside `min` / `max` / `step` it is kept, like a native input does, so
 * the rules of the form and the page still see it.
 */
export function read(
  text: string,
  kind: DateKind,
  { min, max, step }: Limits = {},
): { value: string; problem?: string } {
  if (!text) return { value: '' }
  let value: string
  if (kind === 'time') {
    const match = /^(\d{2}):(\d{2})$/.exec(text)
    if (!match || Number(match[1]) > 23 || Number(match[2]) > 59) {
      return { value: '', problem: 'Geçerli bir saat girin (SS:DD, ör. 21:00).' }
    }
    value = text
    const minutes = Number(match[1]) * 60 + Number(match[2])
    if (step && minutes % (step / 60) !== 0) {
      return {
        value,
        problem: step === 3600 ? 'Tam saat girin (ör. 21:00).' : 'Bu saat seçilemez.',
      }
    }
  } else {
    const match = /^(\d{2})\.(\d{2})\.(\d{4})(?: (\d{2}):(\d{2}))?$/.exec(text)
    if (!match || (kind === 'datetime') !== (match[4] !== undefined)) {
      return { value: '', problem: `${PLACEHOLDER[kind]} biçiminde girin.` }
    }
    const [, day, month, year, hour, minute] = match
    const date = new Date(Date.UTC(Number(year), Number(month) - 1, Number(day)))
    if (date.getUTCMonth() !== Number(month) - 1 || Number(year) < 1900) {
      return { value: '', problem: `${day}.${month}.${year} geçerli bir tarih değil.` }
    }
    value = `${year}-${month}-${day}`
    if (kind === 'datetime') {
      if (Number(hour) > 23 || Number(minute) > 59) {
        return { value: '', problem: `${hour}:${minute} geçerli bir saat değil.` }
      }
      value += `T${hour}:${minute}`
    }
  }
  if (min && value < min) return { value, problem: `En erken ${toText(min)} seçilebilir.` }
  if (max && value > max) return { value, problem: `En geç ${toText(max)} seçilebilir.` }
  return { value }
}
