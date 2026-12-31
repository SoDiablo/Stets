/** Member administration (/uyeler) and the member's own screens (content: P3-K2, #116). */
import type { RouteObject } from 'react-router'
import { lazyPage } from '../../shared/routing'
import { PlaceholderPage } from '../../shared/ui/PlaceholderPage'

export const membersRoutes: RouteObject[] = [
  { index: true, ...lazyPage(() => import('./MembersPage').then((m) => m.MembersPage)) },
]

const placeholder = (title: string): RouteObject[] => [
  { index: true, element: <PlaceholderPage title={title} /> },
]
export const myReservationsRoutes = placeholder('Randevularım')
export const mySubscriptionRoutes = placeholder('Aboneliğim')
export const myNotificationsRoutes = placeholder('Bildirimlerim')
