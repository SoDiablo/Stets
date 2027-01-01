/** The area and day staff chose last, kept until the browser tab is closed. */
import { todayIso } from '../maintenance/record-schema'

const KEY = 'stets.v1.lastBooking'

export interface LastChoice {
  sport: string
  areaId: string
  start: string
}

export function readLastChoice(): LastChoice | null {
  try {
    const saved = JSON.parse(window.sessionStorage.getItem(KEY) ?? 'null') as LastChoice | null
    // A day that is over cannot be booked.
    return saved && { ...saved, start: [saved.start, todayIso()].sort()[1] }
  } catch {
    return null
  }
}

export function saveLastChoice(choice: LastChoice): void {
  try {
    window.sessionStorage.setItem(KEY, JSON.stringify(choice))
  } catch {
    // Storage is blocked: the form just starts empty next time.
  }
}
