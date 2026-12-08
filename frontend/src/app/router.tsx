import { createBrowserRouter, type RouteObject } from 'react-router'
import { LoginPage } from '../features/auth/LoginPage'
import type { PageKey } from '../shared/permissions'
import type { Crumb } from '../shared/ui/PageHeader'
import { AppLayout } from './AppLayout'
import { RequireAuth, RequireRole } from './guards'
import { NotFoundPage } from './pages/NotFoundPage'
import { PlaceholderPage } from './pages/PlaceholderPage'
import { RouteFallback } from './pages/RouteFallback'

interface PageRoute {
  path: string
  page: PageKey
  title: string
  breadcrumb?: readonly Crumb[]
}

/**
 * Authenticated pages (system-architecture §6). Each is a placeholder until its owner's screen
 * replaces it in M2; owners register their screens here through M1-KUS-07's skeletons.
 */
const PAGES: readonly PageRoute[] = [
  { path: '/', page: 'dashboard', title: 'Genel Bakış' },
  {
    path: '/stok',
    page: 'stok',
    title: 'Ürün / Stok Listesi',
    breadcrumb: [{ label: 'Stok Yönetimi' }, { label: 'Ürün Listesi' }],
  },
  { path: '/zimmet', page: 'zimmet', title: 'Zimmet / İade' },
  { path: '/sahalar', page: 'sahalar', title: 'Saha Yönetimi' },
  { path: '/bakim', page: 'bakim', title: 'Bakım & Onarım' },
  { path: '/arizalar', page: 'arizalar', title: 'Arıza Takibi' },
  { path: '/raporlar', page: 'raporlar', title: 'Raporlar' },
  {
    path: '/kullanicilar',
    page: 'kullanicilar',
    title: 'Kullanıcı Yönetimi',
    breadcrumb: [{ label: 'Kullanıcı Yönetimi' }],
  },
  { path: '/ayarlar', page: 'ayarlar', title: 'Ayarlar' },
]

const pageRoutes: RouteObject[] = PAGES.map(({ path, page, title, breadcrumb }) => ({
  ...(path === '/' ? { index: true } : { path }),
  element: (
    <RequireRole page={page}>
      <PlaceholderPage title={title} breadcrumb={breadcrumb} />
    </RequireRole>
  ),
}))

// Component gallery for comparing with the design reference; development builds only.
const devRoutes: RouteObject[] = import.meta.env.DEV
  ? [
      {
        path: '/tasarim',
        HydrateFallback: RouteFallback,
        lazy: async () => ({
          Component: (await import('./pages/DesignSystemPage')).DesignSystemPage,
        }),
      },
    ]
  : []

export const routes: RouteObject[] = [
  { path: '/giris', element: <LoginPage /> },
  {
    path: '/parola-sifirla',
    HydrateFallback: RouteFallback,
    lazy: async () => ({
      Component: (await import('../features/auth/PasswordResetPage')).PasswordResetPage,
    }),
  },
  {
    element: <RequireAuth />,
    children: [
      {
        element: <AppLayout />,
        children: [...pageRoutes, ...devRoutes, { path: '*', element: <NotFoundPage /> }],
      },
    ],
  },
]

export function createAppRouter() {
  return createBrowserRouter(routes)
}
