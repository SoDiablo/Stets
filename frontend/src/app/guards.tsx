import { lazy, Suspense, type ReactNode } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router'
import { useAuth, usePermission } from '../shared/hooks/useAuth'
import type { PageKey } from '../shared/permissions'
import { Card } from '../shared/ui/Card'
import { ForbiddenState, Skeleton } from '../shared/ui/States'

const PrivacyGate = lazy(() =>
  import('../features/privacy/PrivacyGate').then((m) => ({ default: m.PrivacyGate })),
)

/** Only logged-in users pass; others go to /giris and come back after logging in. */
export function RequireAuth() {
  const { status, user, loggedOut } = useAuth()
  const location = useLocation()

  if (status === 'loading') {
    return (
      <div style={{ maxWidth: 480, margin: '15vh auto' }}>
        <Skeleton lines={3} label="Oturum kontrol ediliyor" />
      </div>
    )
  }
  if (status === 'anonymous') {
    // After an expired session or a deep link, come back here after login; not after logout
    // (the next person on this browser starts at the dashboard).
    return <Navigate to="/giris" replace state={loggedOut ? undefined : { from: location }} />
  }
  if (user?.privacy_notice_required) {
    return (
      <Suspense fallback={<Skeleton lines={5} />}>
        <PrivacyGate />
      </Suspense>
    )
  }
  return <Outlet />
}

/** Shows "Bu sayfaya erişim yetkiniz yok" when the role may not open the page (FR-03). */
export function RequireRole({ page, children }: { page: PageKey; children: ReactNode }) {
  const { canOpenPage, hasRole } = usePermission()
  // "/" is the staff dashboard; a member starts at their own first screen.
  if (page === 'dashboard' && hasRole('UYE')) return <Navigate to="/randevularim" replace />
  return canOpenPage(page) ? (
    children
  ) : (
    <Card>
      <ForbiddenState />
    </Card>
  )
}
