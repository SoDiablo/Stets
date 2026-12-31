/** QR entry/exit (P3-K4). Owner: Kusai. */
import type { RouteObject } from 'react-router'
import { lazyPage } from '../../shared/routing'

export const gatesRoutes: RouteObject[] = [
  { index: true, ...lazyPage(() => import('./GatesPage').then((m) => m.GatesPage)) },
  {
    path: 'okuyucu/:facilityId/:direction',
    ...lazyPage(() => import('./GateReaderPage').then((m) => m.GateReaderPage)),
  },
]
export const qrScanRoutes: RouteObject[] = [
  { index: true, ...lazyPage(() => import('./QrScanPage').then((m) => m.QrScanPage)) },
]
export const qrShowRoutes: RouteObject[] = [
  { index: true, ...lazyPage(() => import('./QrShowPage').then((m) => m.QrShowPage)) },
]
