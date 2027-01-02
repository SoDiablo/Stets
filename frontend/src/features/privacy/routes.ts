/** KVKK (#178): public texts, the member's data and the Yönetici's requests. */
import type { RouteObject } from 'react-router'
import { lazyPage } from '../../shared/routing'

export const publicPrivacyRoutes: RouteObject[] = [
  { path: '/kvkk', ...lazyPage(() => import('./PrivacyPages').then((m) => m.NoticePage)) },
  { path: '/gizlilik', ...lazyPage(() => import('./PrivacyPages').then((m) => m.PolicyPage)) },
]
export const myDataRoutes: RouteObject[] = [
  { index: true, ...lazyPage(() => import('./MyDataPage').then((m) => m.MyDataPage)) },
]
export const erasureRequestsRoutes: RouteObject[] = [
  {
    index: true,
    ...lazyPage(() => import('./ErasureRequestsPage').then((m) => m.ErasureRequestsPage)),
  },
]
