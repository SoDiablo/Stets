/** Abonelikler (/abonelikler, P3-L1 #125). Owner: Lina. */
import type { RouteObject } from 'react-router'
import { lazyPage } from '../../shared/routing'

export const subscriptionsRoutes: RouteObject[] = [
  {
    index: true,
    ...lazyPage(() => import('./SubscriptionsPage').then((m) => m.SubscriptionsPage)),
  },
]
export const plansRoutes: RouteObject[] = [
  { index: true, ...lazyPage(() => import('./PlansPage').then((m) => m.PlansPage)) },
]
export const paymentsRoutes: RouteObject[] = [
  { index: true, ...lazyPage(() => import('./PaymentsPage').then((m) => m.PaymentsPage)) },
]
