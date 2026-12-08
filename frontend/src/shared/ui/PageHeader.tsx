import type { ReactNode } from 'react'
import { Link } from 'react-router'
import styles from './PageHeader.module.css'

export interface Crumb {
  label: string
  /** Omit for the current page (last crumb). */
  to?: string
}

export interface PageHeaderProps {
  title: string
  /** "Stok Yönetimi / Ürün Listesi" — small and muted, above the title. */
  breadcrumb?: readonly Crumb[]
  /** Primary page action on the right (full width under 640 px). */
  actions?: ReactNode
}

/** Breadcrumb → page title (24/700) + primary action (design reference §3, "Content"). */
export function PageHeader({ title, breadcrumb, actions }: PageHeaderProps) {
  return (
    <div>
      <title>{`${title} — STETS`}</title>
      {breadcrumb && breadcrumb.length > 0 ? (
        <nav aria-label="Konum">
          <ol className={styles.crumbs}>
            {breadcrumb.map((crumb, index) => (
              <li
                key={crumb.label}
                aria-current={index === breadcrumb.length - 1 ? 'page' : undefined}
              >
                {crumb.to ? <Link to={crumb.to}>{crumb.label}</Link> : crumb.label}
              </li>
            ))}
          </ol>
        </nav>
      ) : null}
      <div className={styles.head}>
        <h1>{title}</h1>
        {actions ? <div className={styles.actions}>{actions}</div> : null}
      </div>
    </div>
  )
}
