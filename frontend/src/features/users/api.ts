/**
 * /roles and /users (api-contracts §3). Owner: Kusai — M2-KUS-01.
 * Yönetici only. Users are made passive with `setStatus` (BR-16); only an account that was never
 * used can be deleted (#178, features/records).
 */
import type { User as SessionUser } from '../../shared/api/auth'
import { api, type Page } from '../../shared/api/client'
import type { RoleName } from '../../shared/labels/tr'

export interface User extends SessionUser {
  phone: string | null
}

export interface RoleOption {
  role_id: number
  role_name: RoleName
  description: string | null
}

export interface UserFilters {
  q: string
  role: RoleName | ''
  /** The passive accounts too. */
  passive: boolean
  page: number
}

export interface UserCreateBody {
  full_name: string
  email: string
  phone: string
  role_id: number
  password: string
}

export type UserUpdateBody = Partial<Omit<UserCreateBody, 'password'>>

export const PAGE_SIZE = 20

export const userKeys = {
  all: ['users'] as const,
  list: (filters: UserFilters) => ['users', 'list', filters] as const,
  roles: ['roles'] as const,
}

export const usersApi = {
  roles: (signal?: AbortSignal) => api.get<RoleOption[]>('/roles', undefined, { signal }),
  list: ({ q, role, passive, page }: UserFilters, signal?: AbortSignal) =>
    api.get<Page<User>>(
      '/users',
      {
        q,
        role,
        is_active: passive ? undefined : true,
        page,
        page_size: PAGE_SIZE,
      },
      { signal },
    ),
  create: (body: UserCreateBody) => api.post<User>('/users', body),
  update: (userId: number, body: UserUpdateBody) => api.patch<User>(`/users/${userId}`, body),
  setStatus: (userId: number, isActive: boolean) =>
    api.patch<User>(`/users/${userId}/status`, { is_active: isActive }),
}
