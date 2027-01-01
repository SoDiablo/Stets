/** /members (P3-K1): self-registration, and member accounts opened by Yönetici / Teknik Personel. */
import type { User } from '../../shared/api/auth'
import { api, type Page } from '../../shared/api/client'
import type { PersonType } from '../../shared/labels/tr'

export interface Member extends User {
  phone: string | null
  person_id: number | null
}

export interface MemberRegisterBody {
  full_name: string
  email: string
  phone: string
  password: string
}

export interface MemberCreateBody extends MemberRegisterBody {
  /** Link an existing person; without it a new person record is created. */
  person_id?: number
}

export interface LinkablePerson {
  person_id: number
  full_name: string
  person_type: PersonType
  team_unit: string | null
  phone: string | null
}

export type MemberUpdateBody = Pick<MemberRegisterBody, 'full_name' | 'phone'>

export const PAGE_SIZE = 20

export const memberKeys = {
  all: ['members'] as const,
  list: (q: string, page: number) => ['members', 'list', q, page] as const,
  search: ['members', 'search'] as const,
  linkable: (q: string) => ['members', 'linkable', q] as const,
}

export const membersApi = {
  register: (body: MemberRegisterBody) =>
    api.post<Member>('/members/register', body, { allowUnauthenticated: true }),
  list: (q: string, page: number, signal?: AbortSignal) =>
    api.get<Page<Member>>('/members', { q, page, page_size: PAGE_SIZE }, { signal }),
  create: (body: MemberCreateBody) => api.post<Member>('/members', body),
  update: (userId: number, body: MemberUpdateBody) => api.patch<Member>(`/members/${userId}`, body),
  linkablePersons: (q: string, signal?: AbortSignal) =>
    api.get<LinkablePerson[]>('/members/linkable-persons', { q }, { signal }),
}
