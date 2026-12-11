/**
 * Tabs of the Stok Yönetimi area (screen 9.3): Ürünler (/stok) and Kategoriler (/stok/kategoriler).
 * Each tab is its own route, so a tab can be opened by URL and the browser's back button works.
 * Owner: Lina (Linassar) - [L2] #10. The Stok Hareketleri tab is added with [L4] #12.
 */
import type { ReactNode } from 'react'
import { useNavigate } from 'react-router'
import { usePermission } from '../../shared/hooks/useAuth'
import { TabPanel, Tabs, type TabItem } from '../../shared/ui/Tabs'

export type InventoryTab = 'urunler' | 'kategoriler'

const PATHS: Record<InventoryTab, string> = {
  urunler: '/stok',
  kategoriler: '/stok/kategoriler',
}

const ID_PREFIX = 'stok'

export function InventoryTabs({ active, children }: { active: InventoryTab; children: ReactNode }) {
  const navigate = useNavigate()
  const { hasRole } = usePermission()

  const tabs: TabItem<InventoryTab>[] = [{ key: 'urunler', label: 'Ürünler' }]
  // Category management is for Depo Sorumlusu (Yönetici reads) - system-architecture §6.
  if (hasRole('DEPO_SORUMLUSU', 'YONETICI')) tabs.push({ key: 'kategoriler', label: 'Kategoriler' })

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
