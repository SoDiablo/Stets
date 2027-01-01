/** Abonelikler (/abonelikler, P3-L1 #125). Owner: Lina. */
import type { RouteObject } from 'react-router'
import { lazyPage } from '../../shared/routing'

export const subscriptionsRoutes: RouteObject[] = [
  {
    index: true,
    ...lazyPage(() => import('./SubscriptionsPage').then((m) => m.SubscriptionsPage)),
  },
]
