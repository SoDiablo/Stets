/**
 * Routes under /stok. Owner: Lina (Linassar).
 * The shell (app/router.tsx - do not edit it) mounts this list and already checks that the
 * role may open the area (Y, D, T (read), system-architecture §5). Each page loads only when opened.
 */
import type { RouteObject } from 'react-router'
import { lazyPage } from '../../shared/routing'

export const inventoryRoutes: RouteObject[] = [
  { index: true, ...lazyPage(() => import('./InventoryPage').then((m) => m.InventoryPage)) },
  {
    path: 'hareketler',
    ...lazyPage(() => import('./StockMovementsPage').then((m) => m.StockMovementsPage)),
  },
  {
    path: 'kategoriler',
    ...lazyPage(() => import('./CategoriesPage').then((m) => m.CategoriesPage)),
  },
  {
    path: 'urunler/:id',
    ...lazyPage(() => import('./EquipmentDetailPage').then((m) => m.EquipmentDetailPage)),
  },
]
