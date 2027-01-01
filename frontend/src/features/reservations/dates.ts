/** Day and hour texts of the booking screens. */
import { formatDateTime } from '../../shared/format'

const weekday = new Intl.DateTimeFormat('tr-TR', { weekday: 'long', timeZone: 'UTC' })

/** "Salı" */
export const weekdayName = (day: string) => weekday.format(new Date(`${day}T00:00:00Z`))

/** "18:00" (Istanbul time) */
export const hourText = (timestamp: string) => formatDateTime(timestamp).slice(-5)

/** "05.01.2027 18:00–19:00" */
export const slotText = ({ starts_at, ends_at }: { starts_at: string; ends_at: string }) =>
  `${formatDateTime(starts_at)}–${hourText(ends_at)}`
