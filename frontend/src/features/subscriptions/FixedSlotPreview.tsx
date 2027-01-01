/**
 * The weekly dates a fixed-hour subscription would book, with conflicts marked. `conflicts` comes
 * from the backend check (reservations side, not built yet); `null` means "not checked", and the
 * preview says so instead of showing every date as free.
 */
import { formatDate } from '../../shared/format'
import { Badge } from '../../shared/ui/Badge'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { WEEKDAYS } from './labels'
import styles from './Subscriptions.module.css'

export interface FixedSlotPreviewProps {
  /** `YYYY-MM-DD`, in order. */
  dates: readonly string[]
  /** Local start time "HH:MM". */
  startTime: string
  weekday: number
  /** Date → reason ("Saat dolu", "Alan kapalı"); null when the check has not run. */
  conflicts: Readonly<Record<string, string>> | null
}

export function FixedSlotPreview({ dates, startTime, weekday, conflicts }: FixedSlotPreviewProps) {
  const title = `Oluşacak randevular (${WEEKDAYS[weekday]} ${startTime})`
  if (dates.length === 0) {
    return (
      <section className={styles.preview} aria-label="Sabit saat önizlemesi">
        <h3 className={styles.previewTitle}>{title}</h3>
        <p className={styles.muted}>Seçilen dönemde bu güne denk gelen tarih yok.</p>
      </section>
    )
  }
  const conflicted = conflicts ? dates.filter((date) => conflicts[date]) : []
  return (
    <section className={styles.preview} aria-label="Sabit saat önizlemesi">
      <h3 className={styles.previewTitle}>{title}</h3>
      <p className={styles.muted}>
        {dates.length} randevu
        {conflicts ? ` · ${conflicted.length} çakışma` : ''}
      </p>
      {conflicts === null ? (
        <InlineAlert tone="info" title="Çakışma kontrolü yapılmadı">
          Tarihler yalnızca önizlemedir; dolu saatler ve kapalı günler kayıt sırasında kontrol
          edilir.
        </InlineAlert>
      ) : conflicted.length > 0 ? (
        <InlineAlert tone="warning" title={`${conflicted.length} tarihte çakışma var`}>
          Çakışan tarihler kırmızı ile işaretlidir.
        </InlineAlert>
      ) : null}
      <ul className={styles.slots}>
        {dates.map((date) => {
          const reason = conflicts?.[date]
          return (
            <li key={date} className={styles.slot} data-conflict={reason ? 'true' : undefined}>
              <span>{formatDate(date)}</span>
              {conflicts === null ? null : reason ? (
                <Badge tone="danger">Çakışma</Badge>
              ) : (
                <Badge tone="success">Uygun</Badge>
              )}
              {reason ? <span className={styles.slotReason}>{reason}</span> : null}
            </li>
          )
        })}
      </ul>
    </section>
  )
}
