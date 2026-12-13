/**
 * Stok Hareketleri tab of Stok Yönetimi - route /stok/hareketler (FR-08).
 * Owner: Lina (Linassar) - [L4] #12.
 *
 * Yönetici and Depo Sorumlusu read every movement (api-contracts §4); Teknik Personel has no
 * movement screen. Movements are never edited or deleted (BR-15).
 */
import { usePermission } from '../../shared/hooks/useAuth'
import { Card } from '../../shared/ui/Card'
import { Page } from '../../shared/ui/Page'
import { ForbiddenState } from '../../shared/ui/States'
import { InventoryTabs } from './InventoryTabs'
import { MovementList } from './MovementList'

const BREADCRUMB = [{ label: 'Stok Yönetimi' }, { label: 'Stok Hareketleri' }]

export function StockMovementsPage() {
  const { hasRole } = usePermission()

  if (!hasRole('DEPO_SORUMLUSU', 'YONETICI')) {
    return (
      <Page title="Stok Hareketleri" breadcrumb={BREADCRUMB}>
        <Card>
          <ForbiddenState />
        </Card>
      </Page>
    )
  }

  return (
    <Page title="Stok Hareketleri" breadcrumb={BREADCRUMB} wide>
      <Card>
        <InventoryTabs active="hareketler">
          <MovementList caption="Stok hareketleri" />
        </InventoryTabs>
      </Card>
    </Page>
  )
}
