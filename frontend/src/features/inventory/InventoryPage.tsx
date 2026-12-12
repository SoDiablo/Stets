/**
 * Ürün / Stok Listesi - screen 9.3, route /stok.
 * Owner: Lina (Linassar). Filled by: M2-LIN-02 (tabs), M2-LIN-03, M2-LIN-04, M2-LIN-06.
 * The product table replaces the temporary content in [L3] #11 and [L6] #14.
 */
import { Card } from '../../shared/ui/Card'
import { Page } from '../../shared/ui/Page'
import { EmptyState } from '../../shared/ui/States'
import { InventoryTabs } from './InventoryTabs'

export function InventoryPage() {
  return (
    <Page
      title="Ürün / Stok Listesi"
      breadcrumb={[{ label: 'Stok Yönetimi' }, { label: 'Ürün Listesi' }]}
      wide
    >
      <Card>
        <InventoryTabs active="urunler">
          <EmptyState title="Bu ekran hazırlanıyor">
            Ürün listesi bir sonraki sürümde bu alana eklenecek.
          </EmptyState>
        </InventoryTabs>
      </Card>
    </Page>
  )
}
