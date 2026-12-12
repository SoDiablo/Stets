/**
 * /maintenance-plans and /maintenance-records (api-contracts §6). Owner: Hilana (hilananassar).
 * [F2] #18 plans (FR-27, FR-28, BR-11). Nothing is deleted: plans are deactivated.
 */
import { api, type Page } from '../../shared/api/client'
import type { MaintenanceType, PlanDueState } from '../../shared/labels/tr'

export type { MaintenanceType, PlanDueState }

export interface MaintenancePlan {
  plan_id: number
  facility_id: number
  facility_name: string
  maintenance_type: MaintenanceType
  period_days: number
  last_date: string | null
  next_date: string
  is_active: boolean
  /** Derived badge (team policy P-06); null for an inactive plan. */
  due_state: PlanDueState | null
}

export interface PlanFilters {
  facilityId: number | ''
  maintenanceType: MaintenanceType | ''
  /** '' = all plans. */
  active: 'true' | 'false' | ''
  page: number
}

export interface PlanBody {
  facility_id: number
  maintenance_type: MaintenanceType
  period_days: number
  last_date?: string
  next_date?: string
}

export interface PlanUpdateBody {
  period_days?: number
  is_active?: boolean
}

export const PAGE_SIZE = 20

/** Order of the six types in selects (FR-27). */
export const MAINTENANCE_TYPES: readonly MaintenanceType[] = [
  'BICME',
  'HAVALANDIRMA',
  'GUBRELEME',
  'SULAMA',
  'CIM_EKIMI',
  'ILACLAMA',
]

export const maintenanceKeys = {
  all: ['maintenance'] as const,
  plans: (filters: PlanFilters) => ['maintenance', 'plans', filters] as const,
}

export const maintenanceApi = {
  listPlans: ({ facilityId, maintenanceType, active, page }: PlanFilters, signal?: AbortSignal) =>
    api.get<Page<MaintenancePlan>>(
      '/maintenance-plans',
      {
        facility_id: facilityId,
        maintenance_type: maintenanceType,
        is_active: active,
        page,
        page_size: PAGE_SIZE,
      },
      { signal },
    ),
  createPlan: (body: PlanBody) => api.post<MaintenancePlan>('/maintenance-plans', body),
  updatePlan: (id: number, body: PlanUpdateBody) =>
    api.patch<MaintenancePlan>(`/maintenance-plans/${id}`, body),
}
