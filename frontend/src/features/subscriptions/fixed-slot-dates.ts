/**
 * Weekly dates of a fixed-hour subscription, for the preview only. The backend computes the
 * same (reservations/fixed_slots.py `weekly_dates`) and decides; this copy just lets the form
 * show the dates before anything is saved.
 */

const DAY_MS = 86_400_000

function parse(value: string): number | null {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return null
  const time = Date.parse(`${value}T00:00:00Z`)
  return Number.isNaN(time) ? null : time
}

/** 0 = Monday … 6 = Sunday. */
export function weekdayOf(value: string): number | null {
  const time = parse(value)
  return time === null ? null : (new Date(time).getUTCDay() + 6) % 7
}

/**
 * Every date from `startsOn` to `endsOn` (both included) on `weekday` (0 = Monday), as
 * `YYYY-MM-DD`. Empty for incomplete or reversed input.
 */
export function weeklyDates(startsOn: string, endsOn: string, weekday: number): string[] {
  const start = parse(startsOn)
  const end = parse(endsOn)
  if (start === null || end === null || end < start) return []
  if (!Number.isInteger(weekday) || weekday < 0 || weekday > 6) return []
  const first = start + ((weekday - (weekdayOf(startsOn) ?? 0) + 7) % 7) * DAY_MS
  const dates: string[] = []
  for (let day = first; day <= end; day += 7 * DAY_MS) {
    dates.push(new Date(day).toISOString().slice(0, 10))
  }
  return dates
}
