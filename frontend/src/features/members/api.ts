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
  /** The Aydınlatma Metni version the visitor has read (#178). */
  privacy_notice_version: string
}

export interface MemberCreateBody extends Omit<MemberRegisterBody, 'privacy_notice_version'> {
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
  list: (q: string, page: number, passive: boolean) =>
    ['members', 'list', q, page, passive] as const,
  search: ['members', 'search'] as const,
  linkable: (q: string) => ['members', 'linkable', q] as const,
}

export const membersApi = {
  register: (body: MemberRegisterBody) =>
    api.post<Member>('/members/register', body, { allowUnauthenticated: true }),
  /** `passive`: the passive accounts too. */
  list: (q: string, page: number, passive: boolean, signal?: AbortSignal) =>
    api.get<Page<Member>>(
      '/members',
      { q, page, page_size: PAGE_SIZE, is_active: passive ? undefined : true },
      { signal },
    ),
  create: (body: MemberCreateBody) => api.post<Member>('/members', body),
  update: (userId: number, body: MemberUpdateBody) => api.patch<Member>(`/members/${userId}`, body),
  linkablePersons: (q: string, signal?: AbortSignal) =>
    api.get<LinkablePerson[]>('/members/linkable-persons', { q }, { signal }),
}

/** Member photo (#189): picture, upload (POST) and `/remove`. */
export const MY_PHOTO = '/me/photo'
export const photoPath = (userId: number) => `/members/${userId}/photo`
