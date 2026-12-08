/**
 * Routes under /sahalar. Owner: Hilana (hilananassar).
 * The shell (app/router.tsx — do not edit it) mounts this list and already checks that the
 * role may open the area (all roles, system-architecture §5). Each page loads only when opened.
 * Add sub-pages to this list, e.g. { path: ':id', ... } for the facility detail page /sahalar/:id.
 */
import type { RouteObject } from 'react-router'
import { lazyPage } from '../../shared/routing'

export const facilitiesRoutes: RouteObject[] = [
  { index: true, ...lazyPage(() => import('./FacilitiesPage').then((m) => m.FacilitiesPage)) },
]
