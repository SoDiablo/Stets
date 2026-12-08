import { Card } from '../../shared/ui/Card'
import { PageHeader, type Crumb } from '../../shared/ui/PageHeader'
import { EmptyState } from '../../shared/ui/States'

export interface PlaceholderPageProps {
  title: string
  breadcrumb?: readonly Crumb[]
}

/** Empty page for a route whose screen arrives in Milestone 2 (replaced by the owner). */
export function PlaceholderPage({ title, breadcrumb }: PlaceholderPageProps) {
  return (
    <>
      <PageHeader title={title} breadcrumb={breadcrumb} />
      <Card>
        <EmptyState title="Bu ekran hazırlanıyor">
          {title} ekranı bir sonraki sürümde bu alana eklenecek.
        </EmptyState>
      </Card>
    </>
  )
}
