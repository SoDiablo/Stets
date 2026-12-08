import type { ReactNode } from 'react'
import type { Tone } from './tone'
import styles from './Badge.module.css'

export interface BadgeProps {
  tone: Tone
  /** Always the Turkish word: color is never the only signal. */
  children: ReactNode
}

/**
 * Status pill with dot + text. Take label and tone from `shared/labels`:
 *   <Badge tone={facilityStatusTone[f.status]}>{facilityStatusLabel[f.status]}</Badge>
 */
export function Badge({ tone, children }: BadgeProps) {
  return <span className={`${styles.badge} ${styles[tone]}`}>{children}</span>
}
