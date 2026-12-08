import { Card } from './Card'
import { Page } from './Page'
import type { Crumb } from './PageHeader'
import { EmptyState } from './States'

export interface PlaceholderPageProps {
  title: string
  breadcrumb?: readonly Crumb[]
}

/**
 * Temporary content of a screen that arrives in Milestone 2. The owner replaces it with the real
 * screen (keep using <Page> for the title, breadcrumb and action).
 */
export function PlaceholderPage({ title, breadcrumb }: PlaceholderPageProps) {
  return (
    <Page title={title} breadcrumb={breadcrumb}>
      <Card>
        <EmptyState title="Bu ekran hazırlanıyor">
          {title} ekranı bir sonraki sürümde bu alana eklenecek.
        </EmptyState>
      </Card>
    </Page>
  )
}
