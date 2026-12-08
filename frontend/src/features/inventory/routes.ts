/**
 * Routes under /stok. Owner: Lina (Linassar).
 * The shell (app/router.tsx — do not edit it) mounts this list and already checks that the
 * role may open the area (Y, D, T (read), system-architecture §5). Each page loads only when opened.
 * Add sub-pages to this list, e.g. { path: ':id', ... } for /stok/:id, { path: 'kategoriler', ... } for the categories tab.
 */
import type { RouteObject } from 'react-router'
import { lazyPage } from '../../shared/routing'

export const inventoryRoutes: RouteObject[] = [
  { index: true, ...lazyPage(() => import('./InventoryPage').then((m) => m.InventoryPage)) },
]
