import { api, type Page } from '../../shared/api/client'

export interface AuditLog {
  audit_id: number
  user_id: number | null
  user_name: string | null
  user_role: string | null
  action: string
  entity_type: string
  entity_id: number | null
  details: Record<string, unknown> | null
  ip_address: string | null
  created_at: string
  /** Name of the user the row is about (entity_type 'user'), if the user exists. */
  entity_label?: string | null
}

/**
 * Names of the records audit rows point to, by id. Users come with the row (`entity_label`)
 * and from the Kullanıcı filter list; the rest is read from the modules' own list endpoints
 * (`audit` may read only `core`).
 */
export interface NameBook {
  user: Record<number, string>
  person: Record<number, string>
  equipment: Record<number, string>
  facility: Record<number, string>
  category: Record<number, string>
}

export const EMPTY_NAMES: NameBook = {
  user: {},
  person: {},
  equipment: {},
  facility: {},
  category: {},
}

export interface AuditFilters {
  action: string
  /** User id as text ('' = all users). */
  user_id: string
  /** Calendar dates `YYYY-MM-DD` ('' = open). */
  date_from: string
  date_to: string
  page: number
}

export interface AuditUser {
  user_id: number
  full_name: string
}

export const PAGE_SIZE = 20

export const NO_FILTERS: AuditFilters = {
  action: '',
  user_id: '',
  date_from: '',
  date_to: '',
  page: 1,
}

/** Dates are picked in Istanbul time (UTC+3, design reference 2.2), the API compares UTC. */
const ISTANBUL = '+03:00'

export const auditKeys = {
  list: (filters: AuditFilters) => ['audit-logs', filters] as const,
  users: ['audit-logs', 'users'] as const,
  names: ['audit-logs', 'names'] as const,
}

/** id -> name of one list (the backend allows at most 100 rows per page). */
function byId<Row>(rows: readonly Row[], id: (row: Row) => number, name: (row: Row) => string) {
  return Object.fromEntries(rows.map((row) => [id(row), name(row)])) as Record<number, string>
}

/** Every name list; one failing list only leaves its ids unnamed ("Ürün #3"). */
async function names(signal?: AbortSignal): Promise<NameBook> {
  const options = { signal }
  const all = { page: 1, page_size: 100 }
  const [persons, equipment, facilities, categories] = await Promise.allSettled([
    api.get<Page<{ person_id: number; full_name: string }>>('/persons', all, options),
    api.get<Page<{ equipment_id: number; name: string }>>('/equipment', all, options),
    api.get<Page<{ facility_id: number; name: string }>>('/facilities', all, options),
    api.get<{ category_id: number; category_name: string }[]>('/categories', undefined, options),
  ])
  const ok = <T>(result: PromiseSettledResult<T>) =>
    result.status === 'fulfilled' ? result.value : undefined
  return {
    user: {},
    person: byId(
      ok(persons)?.items ?? [],
      (p) => p.person_id,
      (p) => p.full_name,
    ),
    equipment: byId(
      ok(equipment)?.items ?? [],
      (e) => e.equipment_id,
      (e) => e.name,
    ),
    facility: byId(
      ok(facilities)?.items ?? [],
      (f) => f.facility_id,
      (f) => f.name,
    ),
    category: byId(
      ok(categories) ?? [],
      (c) => c.category_id,
      (c) => c.category_name,
    ),
  }
}

export const auditApi = {
  list: (filters: AuditFilters, signal?: AbortSignal) =>
    api.get<Page<AuditLog>>(
      '/audit-logs',
      {
        action: filters.action || undefined,
        user_id: filters.user_id || undefined,
        date_from: filters.date_from ? `${filters.date_from}T00:00:00${ISTANBUL}` : undefined,
        date_to: filters.date_to ? `${filters.date_to}T23:59:59${ISTANBUL}` : undefined,
        page: filters.page,
        page_size: PAGE_SIZE,
      },
      { signal },
    ),
  /** Users for the "Kullanıcı" filter (the backend allows at most 100 per page). */
  users: (signal?: AbortSignal) =>
    api.get<Page<AuditUser>>('/users', { page: 1, page_size: 100 }, { signal }),
  names,
}
