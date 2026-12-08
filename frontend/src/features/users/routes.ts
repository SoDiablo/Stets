/**
 * Routes under /kullanicilar. Owner: Kusai (SoDiablo).
 * The shell (app/router.tsx — do not edit it) mounts this list and already checks that the
 * role may open the area (Y, system-architecture §5). Each page loads only when opened.
 * Add sub-pages to this list, e.g. { path: 'denetim', ... } for the audit log tab /kullanicilar/denetim.
 */
import type { RouteObject } from 'react-router'
import { lazyPage } from '../../shared/routing'

export const usersRoutes: RouteObject[] = [
  { index: true, ...lazyPage(() => import('./UsersPage').then((m) => m.UsersPage)) },
]
