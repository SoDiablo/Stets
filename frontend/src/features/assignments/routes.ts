/**
 * Routes under /zimmet. Owner: Hussam (HUSSAM-ALSHARIF).
 * The shell (app/router.tsx — do not edit it) mounts this list and already checks that the
 * role may open the area (D (Y read), system-architecture §5). Each page loads only when opened.
 * Add sub-pages to this list, e.g. { path: 'kisiler', ... } and { path: 'kisiler/:id', ... } for persons.
 */
import type { RouteObject } from 'react-router'
import { lazyPage } from '../../shared/routing'

export const assignmentsRoutes: RouteObject[] = [
  { index: true, ...lazyPage(() => import('./AssignmentsPage').then((m) => m.AssignmentsPage)) },
  {
    path: 'kisiler/:id',
    ...lazyPage(() => import('./PersonDetailPage').then((m) => m.PersonDetailPage)),
  },
]
