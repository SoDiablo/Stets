/**
 * /facilities (api-contracts §6). Owner: Hilana (hilananassar) — [F1] #17, M2-HIL-01.
 * No delete: a facility is closed with the status KAPALI (team policy P-04).
 */
import { api, type Page } from '../../shared/api/client'
import type { FacilityStatus } from '../../shared/labels/tr'
import type { AreaType } from './area-types'

export type { AreaType, FacilityStatus }

export interface Facility {
  facility_id: number
  name: string
  facility_type: string
  surface_type: string | null
  location: string | null
  capacity: number | null
  status: FacilityStatus
  area_type: AreaType
  parent_facility_id: number | null
  qr_enabled: boolean
  /** Working hours, local time "08:00:00" (P3-H1). */
  opens_at: string
  closes_at: string
}

/** A support area linked to a sport area (P3-Hi1). */
export interface SupportArea {
  facility_id: number
  name: string
  area_type: AreaType
  status: FacilityStatus
}

export interface FacilityDetail extends Facility {
  last_maintenance_date: string | null
  next_maintenance_date: string | null
  open_fault_count: number
  parent_facility_name: string | null
  support_areas: SupportArea[]
}

export interface FacilityStatusChangeEntry {
  history_id: number
  facility_id: number
  old_status: FacilityStatus | null
  new_status: FacilityStatus
  reason: string
  changed_by: number
  changed_by_name: string
  changed_at: string
}

export interface FacilityFilters {
  q: string
  status: FacilityStatus | ''
  availableOnly: boolean
  page: number
  /** P3-Hi1: one area type, or sport (SPOR) / support (DESTEK) areas. */
  areaType?: AreaType | ''
  areaGroup?: 'SPOR' | 'DESTEK'
}

export interface FacilityBody {
  name: string
  facility_type: string
  area_type: AreaType
  parent_facility_id: number | null
  qr_enabled: boolean
  surface_type: string | null
  location: string | null
  capacity: number | null
  opens_at: string
  closes_at: string
}

export interface FacilityStatusBody {
  status: FacilityStatus
  reason: string
}

export const PAGE_SIZE = 20

/** Order of the statuses in selects (FR-24). */
export const FACILITY_STATUSES: readonly FacilityStatus[] = ['ACIK', 'BAKIMDA', 'ARIZALI', 'KAPALI']

export const facilityKeys = {
  all: ['facilities'] as const,
  list: (filters: FacilityFilters) => ['facilities', 'list', filters] as const,
  detail: (id: number) => ['facilities', 'detail', id] as const,
  history: (id: number, page: number) => ['facilities', 'history', id, page] as const,
}

export const facilitiesApi = {
  /** `pageSize` up to 100 (P-06) for selects that list every facility. */
  list: (
    { q, status, availableOnly, page, areaType, areaGroup }: FacilityFilters,
    signal?: AbortSignal,
    pageSize = PAGE_SIZE,
  ) =>
    api.get<Page<Facility>>(
      '/facilities',
      {
        q,
        status,
        available_only: availableOnly || undefined,
        area_type: areaType,
        area_group: areaGroup,
        page,
        page_size: pageSize,
      },
      { signal },
    ),
  get: (id: number, signal?: AbortSignal) =>
    api.get<FacilityDetail>(`/facilities/${id}`, undefined, { signal }),
  history: (id: number, page: number, signal?: AbortSignal) =>
    api.get<Page<FacilityStatusChangeEntry>>(
      `/facilities/${id}/status-history`,
      { page, page_size: PAGE_SIZE },
      { signal },
    ),
  create: (body: FacilityBody) => api.post<Facility>('/facilities', body),
  update: (id: number, body: Partial<FacilityBody>) =>
    api.patch<Facility>(`/facilities/${id}`, body),
  changeStatus: (id: number, body: FacilityStatusBody) =>
    api.post<Facility>(`/facilities/${id}/status`, body),
}
