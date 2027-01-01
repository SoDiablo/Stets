/** RecordCard - the chosen person or member in a form: name, details, warnings, pen button. */
import type { ReactNode } from 'react'
import { IconButton } from './Button'
import { EditIcon } from './icons'
import styles from './RecordCard.module.css'

export interface RecordCardProps {
  /** Accessible name of the card ("Seçilen kişi"). */
  label: string
  title: string
  badges?: ReactNode
  details: { label: string; value: ReactNode }[]
  /** Without it there is no pen: the role may not edit this record. */
  onEdit?: () => void
  editLabel: string
  /** Warnings below the details. */
  children?: ReactNode
}

export function RecordCard({
  label,
  title,
  badges,
  details,
  onEdit,
  editLabel,
  children,
}: RecordCardProps) {
  return (
    <section className={styles.card} aria-label={label}>
      <header className={styles.header}>
        <strong className={styles.title}>{title}</strong>
        {badges}
        {onEdit ? (
          <IconButton className={styles.edit} label={editLabel} onClick={onEdit}>
            <EditIcon />
          </IconButton>
        ) : null}
      </header>
      <dl className={styles.details}>
        {details.map((detail) => (
          <div key={detail.label}>
            <dt>{detail.label}</dt>
            <dd>{detail.value}</dd>
          </div>
        ))}
      </dl>
      {children}
    </section>
  )
}
