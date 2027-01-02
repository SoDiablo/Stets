import { createBrowserRouter, Outlet, type RouteObject } from 'react-router'
import { gatesRoutes, qrScanRoutes, qrShowRoutes } from '../features/access/routes'
import { assignmentsRoutes } from '../features/assignments/routes'
import { auditRoutes } from '../features/audit/routes'
import { LoginPage } from '../features/auth/LoginPage'
import { dashboardRoutes } from '../features/dashboard/routes'
import { facilitiesRoutes } from '../features/facilities/routes'
import { faultsRoutes } from '../features/faults/routes'
import { inventoryRoutes } from '../features/inventory/routes'
import { maintenanceRoutes } from '../features/maintenance/routes'
import {
  membersRoutes,
  myNotificationsRoutes,
  myReservationsRoutes,
  mySubscriptionRoutes,
} from '../features/members/routes'
import {
  erasureRequestsRoutes,
  myDataRoutes,
  publicPrivacyRoutes,
} from '../features/privacy/routes'
import { reportsRoutes } from '../features/reports/routes'
import { equipmentRequestsRoutes, reservationsRoutes } from '../features/reservations/routes'
import { settingsRoutes } from '../features/settings/routes'
import { paymentsRoutes, plansRoutes, subscriptionsRoutes } from '../features/subscriptions/routes'
import { usersRoutes } from '../features/users/routes'
import type { PageKey } from '../shared/permissions'
import { lazyPage } from '../shared/routing'
import { RouteFallback } from '../shared/ui/RouteFallback'
import { AppLayout } from './AppLayout'
import { RequireAuth, RequireRole } from './guards'
import { ErrorPage } from './pages/ErrorPage'
import { NotFoundPage } from './pages/NotFoundPage'

interface Area {
  /** URL segment; null = the dashboard at "/". */
  path: string | null
  page: PageKey
  routes: RouteObject[]
}

/**
 * Every area of the app (system-architecture §6) and its owner's route list
 * (`features/<area>/routes.ts`). The role check for the whole area happens here; owners add their
 * pages and sub-pages only in their own folder and never edit this file (M1-KUS-07).
 */
const AREAS: readonly Area[] = [
  { path: null, page: 'dashboard', routes: dashboardRoutes }, // Kusai
  { path: 'stok', page: 'stok', routes: inventoryRoutes }, // Lina
  { path: 'zimmet', page: 'zimmet', routes: assignmentsRoutes }, // Hussam
  { path: 'sahalar', page: 'sahalar', routes: facilitiesRoutes }, // Hilana
  { path: 'bakim', page: 'bakim', routes: maintenanceRoutes }, // Hilana
  { path: 'arizalar', page: 'arizalar', routes: faultsRoutes }, // Hilana
  { path: 'raporlar', page: 'raporlar', routes: reportsRoutes }, // Kusai
  { path: 'randevular', page: 'randevular', routes: reservationsRoutes }, // Hussam
  { path: 'ekipman-talepleri', page: 'ekipmanTalepleri', routes: equipmentRequestsRoutes }, // Hussam
  { path: 'uyeler', page: 'uyeler', routes: membersRoutes }, // Kusai
  { path: 'abonelikler', page: 'abonelikler', routes: subscriptionsRoutes }, // Lina
  { path: 'abonelik-planlari', page: 'planlar', routes: plansRoutes }, // Kusai (#175)
  { path: 'odemeler', page: 'odemeler', routes: paymentsRoutes }, // Kusai (#175)
  { path: 'kapilar', page: 'kapilar', routes: gatesRoutes }, // Kusai
  { path: 'kullanicilar', page: 'kullanicilar', routes: usersRoutes }, // Kusai
  { path: 'denetim', page: 'denetim', routes: auditRoutes }, // Hussam
  { path: 'kvkk-talepleri', page: 'kvkkTalepleri', routes: erasureRequestsRoutes }, // Kusai (#178)
  { path: 'ayarlar', page: 'ayarlar', routes: settingsRoutes }, // Kusai
  { path: 'randevularim', page: 'randevularim', routes: myReservationsRoutes }, // Kusai
  { path: 'aboneligim', page: 'aboneligim', routes: mySubscriptionRoutes }, // Kusai
  { path: 'qr-okut', page: 'qrOkut', routes: qrScanRoutes }, // Kusai
  { path: 'qr-olustur', page: 'qrOlustur', routes: qrShowRoutes }, // Kusai
  { path: 'bildirimlerim', page: 'bildirimlerim', routes: myNotificationsRoutes }, // Kusai
  { path: 'verilerim', page: 'verilerim', routes: myDataRoutes }, // Kusai (#178)
]

const areaRoutes: RouteObject[] = AREAS.map(({ path, page, routes }) => ({
  ...(path ? { path } : {}),
  element: (
    <RequireRole page={page}>
      <Outlet />
    </RequireRole>
  ),
  children: routes,
}))

// Component gallery for comparing with the design reference; development builds only.
const devRoutes: RouteObject[] = import.meta.env.DEV
  ? [
      {
        path: '/tasarim',
        ...lazyPage(() => import('./pages/DesignSystemPage').then((m) => m.DesignSystemPage)),
      },
    ]
  : []

const appRoutes: RouteObject[] = [
  ...publicPrivacyRoutes,
  { path: '/giris', element: <LoginPage /> },
  {
    path: '/kayit',
    ...lazyPage(() => import('../features/members/RegisterPage').then((m) => m.RegisterPage)),
  },
  {
    path: '/parola-sifirla',
    ...lazyPage(() =>
      import('../features/auth/PasswordResetPage').then((m) => m.PasswordResetPage),
    ),
  },
  {
    element: <RequireAuth />,
    HydrateFallback: RouteFallback,
    children: [
      {
        element: <AppLayout />,
        children: [
          {
            // A broken page keeps the menu.
            errorElement: <ErrorPage />,
            children: [...areaRoutes, ...devRoutes, { path: '*', element: <NotFoundPage /> }],
          },
        ],
      },
    ],
  },
]

/** An unexpected error shows a message instead of a blank screen (#178). */
export const routes: RouteObject[] = [{ errorElement: <ErrorPage />, children: appRoutes }]

export function createAppRouter() {
  return createBrowserRouter(routes)
}
