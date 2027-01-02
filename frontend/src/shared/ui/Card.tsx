import type { HTMLAttributes, ReactNode } from 'react'
import { Link } from 'react-router'
import type { Tone } from './tone'
import styles from './Card.module.css'

export interface CardProps extends Omit<HTMLAttributes<HTMLElement>, 'title'> {
  /** Card title (16/700); rendered as h2 in a header row. */
  title?: ReactNode
  /** Right side of the header: a link ("Tümünü Gör") or an action. */
  action?: ReactNode
  /** Adds the standard 20 px inner padding to the body. */
  padded?: boolean
}

export function Card({ title, action, padded = false, className, children, ...rest }: CardProps) {
  return (
    <section className={[styles.card, className ?? ''].filter(Boolean).join(' ')} {...rest}>
      {title !== undefined ? (
        <div className={styles.head}>
          <h2>{title}</h2>
          {action}
        </div>
      ) : null}
      {padded ? <div className={styles.pad}>{children}</div> : children}
    </section>
  )
}

export interface StatCardProps {
  label: string
  value: ReactNode
  /** One-line subtitle ("ürün minimumda veya altında"). */
  subtitle?: ReactNode
  icon: ReactNode
  /** Semantic color of the icon tile. */
  tone: Tone
  /** The page that lists what is counted; the whole card becomes a link. */
  to?: string
  /** Accessible name of the link, with the number ("Düşük Stok: 3"). */
  linkLabel?: string
}

/** Dashboard indicator: icon tile, label, value (30/700), subtitle. */
export function StatCard({ label, value, subtitle, icon, tone, to, linkLabel }: StatCardProps) {
  const content = (
    <>
      <span className={`${styles.ico} ${styles[tone]}`}>{icon}</span>
      <span className={styles.lbl}>{label}</span>
      <span className={styles.val}>{value}</span>
      {subtitle !== undefined ? <span className={styles.sub}>{subtitle}</span> : null}
    </>
  )
  const className = `${styles.card} ${styles.stat}`
  return to ? (
    <Link to={to} aria-label={linkLabel} className={`${className} ${styles.linked}`}>
      {content}
    </Link>
  ) : (
    <div className={className}>{content}</div>
  )
}
