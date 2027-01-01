/** Weekly table: one column per day, one row per hour; only free hours are buttons. */
import { formatDate } from '../../shared/format'
import type { Slot, SlotState, SlotTable } from './api'
import { hourText, weekdayName } from './dates'
import styles from './Reservations.module.css'

const STATE_TEXT: Record<SlotState, string> = {
  BOS: 'Boş',
  DOLU: 'Dolu',
  KAPALI: 'Kapalı',
  GECMIS: 'Geçti',
}

export interface SlotGridProps {
  table: SlotTable
  areaName: string
  onPick: (slot: Slot) => void
}

export function SlotGrid({ table, areaName, onPick }: SlotGridProps) {
  const hours = table.days[0]?.slots.map((slot) => hourText(slot.starts_at)) ?? []
  return (
    // Focusable, so the keyboard can scroll it sideways on a narrow screen.
    <div className={styles.gridWrap} tabIndex={0} role="region" aria-label="Saat tablosu">
      <table className={styles.grid}>
        <caption className="visually-hidden">{areaName}: boş ve dolu saatler</caption>
        <thead>
          <tr>
            <th scope="col">Saat</th>
            {table.days.map(({ day }) => (
              <th scope="col" key={day}>
                {weekdayName(day)}
                <span>{formatDate(day).slice(0, 5)}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {hours.map((hour, index) => (
            <tr key={hour}>
              <th scope="row">{hour}</th>
              {table.days.map(({ day, slots }) => {
                const slot = slots[index]
                return (
                  <td key={day} data-state={slot.state}>
                    {slot.state === 'BOS' ? (
                      <button
                        type="button"
                        aria-label={`${weekdayName(day)} ${formatDate(day)} ${hour}, boş: seç`}
                        onClick={() => onPick(slot)}
                      >
                        {STATE_TEXT.BOS}
                      </button>
                    ) : (
                      STATE_TEXT[slot.state]
                    )}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
