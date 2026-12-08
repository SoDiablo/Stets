/**
 * Routes under /raporlar. Owner: Kusai (SoDiablo).
 * The shell (app/router.tsx — do not edit it) mounts this list and already checks that the
 * role may open the area (all roles (report types per role), system-architecture §5). Each page loads only when opened.
 * Add sub-pages to this list if the screen needs them.
 */
import type { RouteObject } from 'react-router'
import { lazyPage } from '../../shared/routing'

export const reportsRoutes: RouteObject[] = [
  { index: true, ...lazyPage(() => import('./ReportsPage').then((m) => m.ReportsPage)) },
]
