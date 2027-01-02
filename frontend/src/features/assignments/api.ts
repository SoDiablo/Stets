import { api, type Page } from '../../shared/api/client'
import type { PersonType } from '../../shared/labels/tr'

export type { PersonType }

export interface Person {
  person_id: number
  full_name: string
  person_type: PersonType
  team_unit: string | null
  phone: string | null
  is_active: boolean
  has_open_assignment_exception?: boolean
}
export interface Assignment {
  assignment_id: number
  person: { person_id: number; full_name: string; phone: string | null }
  equipment: { equipment_id: number; name: string; serial_no: string | null }
  issued_by: { user_id: number; full_name: string; phone: string | null }
  quantity: number
  returned_qty: number
  open_qty: number
  issue_date: string
  due_date: string
  return_date: string | null
  return_condition: string | null
  status: string
  is_overdue: boolean
  returns?: AssignmentReturn[]
}
export interface AssignmentReturn {
  return_id: number
  assignment_id: number
  quantity: number
  return_condition: string
  return_date: string
  received_by: number
  fault_id: number | null
  note: string | null
}
export interface Equipment {
  equipment_id: number
  name: string
  stock_qty: number
  status: string
  serial_no: string | null
  /** SERINO: one unit with its own serial number. */
  track_type: 'SAYIMLI' | 'SERINO'
}
export interface PersonBody {
  full_name: string
  person_type: PersonType
  team_unit?: string
  phone: string
}
export const personKeys = {
  all: ['persons'] as const,
  search: ['persons', 'search'] as const,
  history: (id: number) => ['persons', id, 'assignments'] as const,
}

export const personsApi = {
  list: (params: Record<string, string | number | boolean | undefined>, signal?: AbortSignal) =>
    api.get<Page<Person>>('/persons', params, { signal }),
  create: (body: PersonBody) => api.post<Person>('/persons', body),
  update: (id: number, body: Partial<PersonBody>) => api.patch<Person>(`/persons/${id}`, body),
  status: (id: number, is_active: boolean) =>
    api.patch<Person>(`/persons/${id}/status`, { is_active }),
  grantAssignmentException: (id: number, reason: string) =>
    api.post<Person>(`/persons/${id}/assignment-exceptions`, { reason }),
}
export const assignmentsApi = {
  list: (
    params: { page?: number; page_size?: number; overdue_only?: boolean; open_only?: boolean } = {},
  ) => api.get<Page<Assignment>>('/assignments', { page: 1, page_size: 20, ...params }),
  create: (body: { person_id: number; equipment_id: number; quantity: number; due_date: string }) =>
    api.post<Assignment>('/assignments', body),
  equipment: () =>
    api.get<Page<Equipment>>('/equipment', { status: 'AKTIF', page: 1, page_size: 100 }),
  return: (
    id: number,
    body: {
      quantity: number
      return_condition: 'SAGLAM' | 'HASARLI' | 'KAYIP'
      note?: string
      fault_description?: string
      severity?: string
    },
  ) => api.post(`/assignments/${id}/returns`, body),
  getPersonAssignments: (id: number, signal?: AbortSignal) =>
    api.get<{ person: Person; assignments: Assignment[] }>(
      `/persons/${id}/assignments`,
      undefined,
      { signal },
    ),
}
