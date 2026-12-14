import type { RouteObject } from 'react-router'
import { lazyPage } from '../../shared/routing'

export const auditRoutes: RouteObject[] = [
  { index: true, ...lazyPage(() => import('./AuditPage').then((m) => m.AuditPage)) },
]
