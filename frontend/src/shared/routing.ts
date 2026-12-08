import type { ComponentType } from 'react'
import type { RouteObject } from 'react-router'
import { RouteFallback } from './ui/RouteFallback'

/**
 * A route whose page code is loaded only when the page is opened (one bundle per screen):
 *
 *   { index: true, ...lazyPage(() => import('./InventoryPage').then((m) => m.InventoryPage)) }
 */
export function lazyPage(
  load: () => Promise<ComponentType>,
): Pick<RouteObject, 'lazy' | 'HydrateFallback'> {
  return {
    HydrateFallback: RouteFallback,
    lazy: async () => ({ Component: await load() }),
  }
}
