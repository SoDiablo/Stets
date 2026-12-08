import type { ReactNode } from 'react'
import { PageHeader, type Crumb } from './PageHeader'
import styles from './Page.module.css'

export interface PageProps {
  title: string
  breadcrumb?: readonly Crumb[]
  /** Primary page action on the right (full width under 640 px). */
  actions?: ReactNode
  /**
   * Use the full content width (sidebar to the right edge, normal side padding) instead of the
   * centered 1280 px column. Only for list and table pages with many columns (stock,
   * assignments, reports); every other page keeps the default.
   */
  wide?: boolean
  children?: ReactNode
}

/**
 * Page layout for every screen inside the shell: breadcrumb + title + action, then the content.
 *
 *   <Page title="Ürün / Stok Listesi" breadcrumb={[...]} actions={<Button>…</Button>} wide>
 *     <Card>…</Card>
 *   </Page>
 */
export function Page({ title, breadcrumb, actions, wide = false, children }: PageProps) {
  return (
    <div className={styles.page} data-page-width={wide ? 'wide' : 'default'}>
      <PageHeader title={title} breadcrumb={breadcrumb} actions={actions} />
      {children}
    </div>
  )
}
