import { LinkButton } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { EmptyState } from '../../shared/ui/States'
import { SearchIcon } from '../../shared/ui/icons'

export function NotFoundPage() {
  return (
    <Card>
      <EmptyState
        icon={<SearchIcon strokeWidth={1.5} />}
        title="Sayfa bulunamadı"
        action={
          <LinkButton variant="secondary" to="/">
            Dashboard'a Dön
          </LinkButton>
        }
      >
        Adres yanlış yazılmış ya da sayfa kaldırılmış olabilir.
      </EmptyState>
    </Card>
  )
}
