import { api, type Page } from '../../shared/api/client'

export type PersonType = 'PERSONEL' | 'SPORCU'
export interface Person {
  person_id: number
  full_name: string
  person_type: PersonType
  team_unit: string | null
  phone: string | null
  is_active: boolean
}
export interface PersonBody {
  full_name: string
  person_type: PersonType
  team_unit?: string
  phone?: string
}
export const personsApi = {
  list: (params: Record<string, string | number | undefined>) =>
    api.get<Page<Person>>('/persons', params),
  create: (body: PersonBody) => api.post<Person>('/persons', body),
  update: (id: number, body: Partial<PersonBody>) => api.patch<Person>(`/persons/${id}`, body),
  status: (id: number, is_active: boolean) =>
    api.patch<Person>(`/persons/${id}/status`, { is_active }),
}
