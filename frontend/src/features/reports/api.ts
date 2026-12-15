/**
 * Raporlar (UI-4): read-only data for the four report tabs. Owner: Kusai (SoDiablo).
 *
 * The backend `reports` module has no endpoints yet, so every tab reads an existing list
 * endpoint (GET only; this screen never writes). FR-39-41 (PDF/Excel export) are postponed.
 */
import { api, type Page } from '../../shared/api/client'
import type { AssignmentStatus, RoleName, StockState } from '../../shared/labels/tr'
import type { Assignment, Person } from '../assignments/api'
import type { Facility } from '../facilities/api'
import type { Category, Equipment, MovementType, StockMovement } from '../inventory/api'
import type { MaintenanceRecord } from '../maintenance/api'

export type { Assignment, Category, Equipment, Facility, MaintenanceRecord, Person, StockMovement }

export const PAGE_SIZE = 20
/** Filter option lists (products, persons, facilities): one page of at most 100. */
const OPTION_PAGE = { page: 1, page_size: 100 }

export type ReportTab = 'stok' | 'hareketler' | 'zimmetler' | 'bakim'

/**
 * Which role sees which tab. Follows permissions.ts and the backend readers: stock and
 * assignments are Yönetici + Depo Sorumlusu, maintenance is Yönetici + Teknik Personel.
 */
export const REPORT_TABS: readonly { key: ReportTab; label: string; roles: readonly RoleName[] }[] =
  [
    { key: 'stok', label: 'Stok Durumu', roles: ['YONETICI', 'DEPO_SORUMLUSU'] },
    { key: 'hareketler', label: 'Stok Hareketleri', roles: ['YONETICI', 'DEPO_SORUMLUSU'] },
    { key: 'zimmetler', label: 'Zimmetler', roles: ['YONETICI', 'DEPO_SORUMLUSU'] },
    { key: 'bakim', label: 'Bakım', roles: ['YONETICI', 'TEKNIK_PERSONEL'] },
  ]

export interface StockFilters {
  q: string
  category_id: string
  stock_state: StockState | ''
  page: number
}

export interface MovementReportFilters {
  date_from: string
  date_to: string
  /** Narrows the product select only; /stock-movements has no category filter. */
  category_id: string
  equipment_id: string
  movement_type: MovementType | ''
  page: number
}

export interface AssignmentReportFilters {
  date_from: string
  date_to: string
  person_id: string
  status: AssignmentStatus | ''
  page: number
}

export interface MaintenanceReportFilters {
  date_from: string
  date_to: string
  facility_id: string
  page: number
}

export const reportKeys = {
  all: ['reports'] as const,
  stock: (filters: StockFilters) => ['reports', 'stock', filters] as const,
  movements: (filters: MovementReportFilters) => ['reports', 'movements', filters] as const,
  assignments: (filters: AssignmentReportFilters) => ['reports', 'assignments', filters] as const,
  maintenance: (filters: MaintenanceReportFilters) => ['reports', 'maintenance', filters] as const,
  categories: ['reports', 'options', 'categories'] as const,
  products: ['reports', 'options', 'products'] as const,
  persons: ['reports', 'options', 'persons'] as const,
  facilities: ['reports', 'options', 'facilities'] as const,
}

export const reportsApi = {
  stock: ({ q, category_id, stock_state, page }: StockFilters, signal?: AbortSignal) =>
    api.get<Page<Equipment>>(
      '/equipment',
      { q, category_id, stock_state, sort: 'name', page, page_size: PAGE_SIZE },
      { signal },
    ),
  movements: (
    { date_from, date_to, equipment_id, movement_type, page }: MovementReportFilters,
    signal?: AbortSignal,
  ) =>
    api.get<Page<StockMovement>>(
      '/stock-movements',
      { date_from, date_to, equipment_id, movement_type, page, page_size: PAGE_SIZE },
      { signal },
    ),
  assignments: (
    { date_from, date_to, person_id, status, page }: AssignmentReportFilters,
    signal?: AbortSignal,
  ) =>
    api.get<Page<Assignment>>(
      '/assignments',
      { date_from, date_to, person_id, status, page, page_size: PAGE_SIZE },
      { signal },
    ),
  maintenance: (
    { date_from, date_to, facility_id, page }: MaintenanceReportFilters,
    signal?: AbortSignal,
  ) =>
    api.get<Page<MaintenanceRecord>>(
      '/maintenance-records',
      { date_from, date_to, facility_id, page, page_size: PAGE_SIZE },
      { signal },
    ),
  categories: (signal?: AbortSignal) => api.get<Category[]>('/categories', undefined, { signal }),
  products: async (signal?: AbortSignal) =>
    (await api.get<Page<Equipment>>('/equipment', { ...OPTION_PAGE, sort: 'name' }, { signal }))
      .items,
  persons: async (signal?: AbortSignal) =>
    (await api.get<Page<Person>>('/persons', OPTION_PAGE, { signal })).items,
  facilities: async (signal?: AbortSignal) =>
    (await api.get<Page<Facility>>('/facilities', { ...OPTION_PAGE, sort: 'name' }, { signal }))
      .items,
}

/** "2026-12-01" > "2026-11-30": the range is backwards, so no request is sent. */
export function invalidRange(from: string, to: string): boolean {
  return from !== '' && to !== '' && from > to
}
