/**
 * Routes under /sahalar. Owner: Hilana (hilananassar).
 * The shell (app/router.tsx — do not edit it) mounts this list and already checks that the
 * role may open the area (all roles, system-architecture §5). Each page loads only when opened.
 */
import type { RouteObject } from 'react-router'
import { lazyPage } from '../../shared/routing'

export const facilitiesRoutes: RouteObject[] = [
  { index: true, ...lazyPage(() => import('./FacilitiesPage').then((m) => m.FacilitiesPage)) },
  {
    path: ':id',
    ...lazyPage(() => import('./FacilityDetailPage').then((m) => m.FacilityDetailPage)),
  },
]
