/** Member administration (/uyeler) and the member's own screens (P3-K2). */
import type { RouteObject } from 'react-router'
import { lazyPage } from '../../shared/routing'
import { newReservationRoute } from '../reservations/routes'

export const membersRoutes: RouteObject[] = [
  { index: true, ...lazyPage(() => import('./MembersPage').then((m) => m.MembersPage)) },
]
export const myReservationsRoutes: RouteObject[] = [
  {
    index: true,
    ...lazyPage(() => import('./MyReservationsPage').then((m) => m.MyReservationsPage)),
  },
  newReservationRoute,
]
export const mySubscriptionRoutes: RouteObject[] = [
  {
    index: true,
    ...lazyPage(() => import('./MySubscriptionPage').then((m) => m.MySubscriptionPage)),
  },
]
export const myNotificationsRoutes: RouteObject[] = [
  {
    index: true,
    ...lazyPage(() => import('./MyNotificationsPage').then((m) => m.MyNotificationsPage)),
  },
]
