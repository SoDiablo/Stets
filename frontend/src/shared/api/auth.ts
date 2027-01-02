/** /auth endpoints (api-contracts §3). */
import type { RoleName } from '../labels/tr'
import { api } from './client'

export interface Role {
  role_id: number
  role_name: RoleName
}

/** GET /auth/me */
export interface SessionUser {
  user_id: number
  full_name: string
  email: string
  role: Role
  /** A member must read and confirm the Aydınlatma Metni first (#178). */
  privacy_notice_required?: boolean
}

/** User object (login response, user management). */
export interface User extends SessionUser {
  is_active: boolean
  locked_until: string | null
  created_at: string
  /** Set after an approved KVKK request; the account cannot be edited any more. */
  anonymized_at?: string | null
}

export const authApi = {
  login: (email: string, password: string) =>
    api.post<User>('/auth/login', { email, password }, { allowUnauthenticated: true }),
  logout: () => api.post<void>('/auth/logout', undefined, { allowUnauthenticated: true }),
  /** POST /auth/password/change (FR-05): 204; 400 wrong current / weak new, 409 same as old. */
  changePassword: (currentPassword: string, newPassword: string) =>
    api.post<void>('/auth/password/change', {
      current_password: currentPassword,
      new_password: newPassword,
    }),
  /** The current session's user; 401 when there is none (not an "expired" event). */
  me: (signal?: AbortSignal) =>
    api.get<SessionUser>('/auth/me', undefined, { signal, allowUnauthenticated: true }),
}
