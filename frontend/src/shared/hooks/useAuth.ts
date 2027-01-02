import { createContext, useContext } from 'react'
import type { SessionUser, User } from '../api/auth'
import type { RoleName } from '../labels/tr'
import { canOpen, type PageKey } from '../permissions'

export type AuthStatus = 'loading' | 'authenticated' | 'anonymous'

export interface AuthState {
  status: AuthStatus
  user: SessionUser | null
  /** True after a 401 ended the session (30 minutes of inactivity, or the user was deactivated). */
  sessionExpired: boolean
  /** True after "Çıkış yap": the next login starts at the dashboard, not at the last page. */
  loggedOut: boolean
  login: (email: string, password: string) => Promise<User>
  logout: () => Promise<void>
  /** The member has confirmed the Aydınlatma Metni: open the app. */
  noticeConfirmed: () => void
}

export const AuthContext = createContext<AuthState | null>(null)

/** The logged-in user and the login/logout actions. */
export function useAuth(): AuthState {
  const auth = useContext(AuthContext)
  if (!auth) throw new Error('useAuth must be used inside <AuthProvider>')
  return auth
}

/**
 * Role checks for showing or hiding UI. The backend decides; this only avoids dead ends.
 *
 *   const { hasRole, canOpenPage } = usePermission()
 *   {hasRole('DEPO_SORUMLUSU') ? <Button>Yeni Ürün Ekle</Button> : null}
 */
export function usePermission() {
  const { user } = useAuth()
  const role = user?.role.role_name
  return {
    role,
    hasRole: (...roles: RoleName[]) => role !== undefined && roles.includes(role),
    canOpenPage: (page: PageKey) => canOpen(page, role),
  }
}
