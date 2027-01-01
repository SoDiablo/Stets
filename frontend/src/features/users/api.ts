/**
 * /roles and /users (api-contracts §3). Owner: Kusai — M2-KUS-01.
 * Yönetici only; there is no delete (BR-16) — users are made passive with `setStatus`.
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

export type UserStatusFilter = '' | 'aktif' | 'pasif'

export interface UserFilters {
  q: string
  role: RoleName | ''
  status: UserStatusFilter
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
  list: ({ q, role, status, page }: UserFilters, signal?: AbortSignal) =>
    api.get<Page<User>>(
      '/users',
      {
        q,
        role,
        is_active: status === '' ? undefined : status === 'aktif',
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
