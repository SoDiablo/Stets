/** The Turkish month calendar behind the button of a date field (week starts on Monday). */
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { addDays, todayIso } from '../format'
import { Button } from './Button'
import styles from './DateField.module.css'
import { toText } from './date-text'

const MONTHS = [
  'Ocak',
  'Şubat',
  'Mart',
  'Nisan',
  'Mayıs',
  'Haziran',
  'Temmuz',
  'Ağustos',
  'Eylül',
  'Ekim',
  'Kasım',
  'Aralık',
]
const WEEKDAYS = ['Pazartesi', 'Salı', 'Çarşamba', 'Perşembe', 'Cuma', 'Cumartesi', 'Pazar']
const DEFAULT_TIME = '09:00'
const WIDTH = 308

/** 0 = Monday. */
const weekday = (iso: string) => (new Date(`${iso}T00:00:00Z`).getUTCDay() + 6) % 7

/** The same day `months` later, or the last day of a shorter month. */
function addMonths(iso: string, months: number): string {
  const [year, month, day] = iso.split('-').map(Number)
  const lastDay = new Date(Date.UTC(year, month + months, 0)).getUTCDate()
  const date = new Date(Date.UTC(year, month - 1 + months, Math.min(day, lastDay)))
  return date.toISOString().slice(0, 10)
}

const two = (value: number) => String(value).padStart(2, '0')

export interface CalendarProps {
  /** "YYYY-MM-DD", with "THH:mm" when `withTime`, or "". */
  value: string
  withTime: boolean
  min?: string
  max?: string
  /** The button that opened it: the calendar appears next to it and gives the focus back. */
  anchor: HTMLElement
  onPick: (value: string) => void
  onClose: () => void
}

export function Calendar({
  value,
  withTime,
  min = '',
  max = '',
  anchor,
  onPick,
  onClose,
}: CalendarProps) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [first, last] = [min.slice(0, 10), max.slice(0, 10)]
  const allowed = (day: string) => (!first || day >= first) && (!last || day <= last)
  const nearest = (day: string) => (first && day < first ? first : last && day > last ? last : day)
  const today = todayIso()
  const selected = value.slice(0, 10)
  const time = value.slice(11, 16) || DEFAULT_TIME
  const [cursor, setCursor] = useState(() => nearest(selected || today))
  const [year, month] = cursor.split('-').map(Number)

  useEffect(() => {
    const element = dialog.current
    if (!element) return
    element.showModal()
    const box = anchor.getBoundingClientRect()
    const height = element.offsetHeight
    const below = box.bottom + 6
    const top = below + height <= window.innerHeight ? below : box.top - 6 - height
    const left = Math.min(box.right - WIDTH, window.innerWidth - WIDTH - 8)
    element.style.top = `${Math.max(8, Math.min(top, window.innerHeight - height - 8))}px`
    element.style.left = `${Math.max(8, left)}px`
    return () => anchor.focus()
  }, [anchor])

  useEffect(() => {
    dialog.current?.querySelector<HTMLElement>(`[data-day="${cursor}"]`)?.focus()
  }, [cursor])

  const pick = (day: string, at = time) => {
    setCursor(day)
    onPick(withTime ? `${day}T${at}` : day)
    if (!withTime) onClose()
  }

  const onKeyDown = (event: KeyboardEvent) => {
    const next = {
      ArrowLeft: () => addDays(cursor, -1),
      ArrowRight: () => addDays(cursor, 1),
      ArrowUp: () => addDays(cursor, -7),
      ArrowDown: () => addDays(cursor, 7),
      Home: () => addDays(cursor, -weekday(cursor)),
      End: () => addDays(cursor, 6 - weekday(cursor)),
      PageUp: () => addMonths(cursor, event.shiftKey ? -12 : -1),
      PageDown: () => addMonths(cursor, event.shiftKey ? 12 : 1),
    }[event.key]
    if (!next) return
    event.preventDefault()
    setCursor(nearest(next()))
  }

  const monthStart = `${cursor.slice(0, 7)}-01`
  const days = new Date(Date.UTC(year, month, 0)).getUTCDate()
  const cells = [
    ...Array<null>(weekday(monthStart)).fill(null),
    ...Array.from({ length: days }, (_, index) => addDays(monthStart, index)),
  ]
  const weeks = Array.from({ length: Math.ceil(cells.length / 7) }, (_, index) =>
    cells.slice(index * 7, index * 7 + 7),
  )
  const move = (months: number) => () => setCursor(nearest(addMonths(cursor, months)))
  const [hour, minute] = time.split(':')
  const minutes = Array.from({ length: 12 }, (_, index) => two(index * 5))
  if (!minutes.includes(minute)) minutes.push(minute)

  return (
    <dialog
      ref={dialog}
      className={styles.calendar}
      aria-label={withTime ? 'Tarih ve saat seçin' : 'Tarih seçin'}
      onCancel={(event) => {
        event.preventDefault()
        event.stopPropagation() // Esc must not also close the modal the field is in
        onClose()
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <div className={styles.calendarBody}>
        <div className={styles.monthBar}>
          <button
            type="button"
            aria-label="Önceki ay"
            disabled={Boolean(first) && monthStart <= first}
            onClick={move(-1)}
          >
            <ChevronLeft size={18} aria-hidden="true" />
          </button>
          <strong aria-live="polite">
            {MONTHS[month - 1]} {year}
          </strong>
          <button
            type="button"
            aria-label="Sonraki ay"
            disabled={Boolean(last) && last.slice(0, 7) <= cursor.slice(0, 7)}
            onClick={move(1)}
          >
            <ChevronRight size={18} aria-hidden="true" />
          </button>
        </div>
        <table className={styles.days} role="grid" onKeyDown={onKeyDown}>
          <thead>
            <tr>
              {WEEKDAYS.map((name) => (
                <th key={name} scope="col" abbr={name}>
                  {name === 'Cumartesi' ? 'Ct' : name === 'Pazartesi' ? 'Pt' : name.slice(0, 2)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {weeks.map((week, row) => (
              <tr key={row}>
                {Array.from({ length: 7 }, (_, column) => {
                  const day = week[column]
                  return (
                    <td key={column} aria-selected={day ? day === selected : undefined}>
                      {day ? (
                        <button
                          type="button"
                          data-day={day}
                          aria-label={`${Number(day.slice(8))} ${MONTHS[month - 1]} ${year} ${WEEKDAYS[column]}`}
                          aria-current={day === today ? 'date' : undefined}
                          aria-pressed={day === selected}
                          tabIndex={day === cursor ? 0 : -1}
                          disabled={!allowed(day)}
                          onClick={() => pick(day)}
                        >
                          {Number(day.slice(8))}
                        </button>
                      ) : null}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
        {withTime ? (
          <div className={styles.timeRow}>
            <span aria-hidden="true">Saat</span>
            <select
              aria-label="Saat"
              value={hour}
              onChange={(event) => pick(selected || cursor, `${event.target.value}:${minute}`)}
            >
              {Array.from({ length: 24 }, (_, index) => (
                <option key={index}>{two(index)}</option>
              ))}
            </select>
            <span aria-hidden="true">:</span>
            <select
              aria-label="Dakika"
              value={minute}
              onChange={(event) => pick(selected || cursor, `${hour}:${event.target.value}`)}
            >
              {minutes.map((item) => (
                <option key={item}>{item}</option>
              ))}
            </select>
          </div>
        ) : null}
        <div className={styles.calendarFooter}>
          <Button
            variant="ghost"
            disabled={!allowed(today)}
            onClick={() => pick(today)}
            title={toText(today)}
          >
            Bugün
          </Button>
          <Button
            variant="ghost"
            disabled={!value}
            onClick={() => {
              onPick('')
              onClose()
            }}
          >
            Temizle
          </Button>
          {withTime ? <Button onClick={onClose}>Tamam</Button> : null}
        </div>
      </div>
    </dialog>
  )
}
