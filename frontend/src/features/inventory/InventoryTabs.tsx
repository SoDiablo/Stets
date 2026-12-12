/**
 * Tabs of the Stok Yönetimi area (screen 9.3): Ürünler (/stok), Stok Hareketleri
 * (/stok/hareketler) and Kategoriler (/stok/kategoriler), in the design reference order.
 * Each tab is its own route, so a tab can be opened by URL and the browser's back button works.
 * Owner: Lina (Linassar) - [L2] #10, Stok Hareketleri added with [L4] #12.
 */
import type { ReactNode } from 'react'
import { useNavigate } from 'react-router'
import { usePermission } from '../../shared/hooks/useAuth'
import { TabPanel, Tabs, type TabItem } from '../../shared/ui/Tabs'

export type InventoryTab = 'urunler' | 'hareketler' | 'kategoriler'

const PATHS: Record<InventoryTab, string> = {
  urunler: '/stok',
  hareketler: '/stok/hareketler',
  kategoriler: '/stok/kategoriler',
}

const ID_PREFIX = 'stok'

export function InventoryTabs({ active, children }: { active: InventoryTab; children: ReactNode }) {
  const navigate = useNavigate()
  const { hasRole } = usePermission()

  const tabs: TabItem<InventoryTab>[] = [{ key: 'urunler', label: 'Ürünler' }]
  // Movement history and category management are for Depo Sorumlusu and Yönetici
  // (api-contracts §4, system-architecture §6); Teknik Personel reads the product list only.
  if (hasRole('DEPO_SORUMLUSU', 'YONETICI')) {
    tabs.push({ key: 'hareketler', label: 'Stok Hareketleri' })
    tabs.push({ key: 'kategoriler', label: 'Kategoriler' })
  }

  return (
    <>
      <Tabs
        tabs={tabs}
        value={active}
        onChange={(key) => navigate(PATHS[key])}
        label="Stok Yönetimi bölümleri"
        idPrefix={ID_PREFIX}
      />
      <TabPanel idPrefix={ID_PREFIX} tabKey={active}>
        {children}
      </TabPanel>
    </>
  )
}
