import type { ReactNode } from 'react'
import type { Tone } from './tone'
import styles from './InlineAlert.module.css'

export interface InlineAlertProps {
  tone: Tone
  /** Bold first line: what happened ("Zimmet yapılamadı"). */
  title?: ReactNode
  /** What to do next. */
  children?: ReactNode
  /** Rule id for testers (e.g. "BR-04"), shown in small text. */
  rule?: string
  /** `alert` (default for danger/warning) announces immediately; `status` politely. */
  role?: 'alert' | 'status'
  id?: string
}

/** For 409 rule errors at the top of a form and for the lock-out message (FR-02). */
export function InlineAlert({ tone, title, children, rule, role, id }: InlineAlertProps) {
  const announce = role ?? (tone === 'danger' || tone === 'warning' ? 'alert' : 'status')
  return (
    <div className={`${styles.alert} ${styles[tone]}`} role={announce} id={id}>
      <div>
        {title !== undefined ? <b>{title}</b> : null}
        {children}
        {rule ? ` (${rule})` : null}
      </div>
    </div>
  )
}
