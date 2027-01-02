/**
 * /maintenance-plans and /maintenance-records (api-contracts §6). Owner: Hilana (hilananassar).
 * [F2] #18 plans (FR-27, FR-28, BR-11); [F3] #19 records (FR-29, FR-31, FR-32, BR-13).
 * Nothing is deleted: plans are deactivated, records are never edited or deleted (BR-15).
 */
import { api, type Page } from '../../shared/api/client'
import {
  maintenanceTypeLabel,
  type MaintenanceType,
  type PlanDueState,
} from '../../shared/labels/tr'
import type { AreaType } from '../facilities/area-types'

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
  /** '' = the passive plans too. */
  active: 'true' | ''
  /** Due within 3 days, overdue ones included (the dashboard card). */
  dueSoon?: boolean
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

/** Every type, in select order (FR-27; P3-Hi2 #131 adds the non-grass types). */
export const MAINTENANCE_TYPES: readonly MaintenanceType[] = [
  'BICME',
  'HAVALANDIRMA',
  'GUBRELEME',
  'SULAMA',
  'CIM_EKIMI',
  'ILACLAMA',
  'ZEMIN_TEMIZLIGI',
  'CIZGI_ZEMIN_BOYAMA',
  'FILE_KONTROLU',
  'POTA_KONTROLU',
  'SU_ANALIZI',
  'FILTRE_TEMIZLIGI',
  'HIJYEN_DEZENFEKSIYON',
  'CIHAZ_BAKIMI',
  'TESISAT_KONTROLU',
]

const SUPPORT_AREA_MAINTENANCE: readonly MaintenanceType[] = [
  'HIJYEN_DEZENFEKSIYON',
  'TESISAT_KONTROLU',
]

/**
 * P3-Hi2 (#131): the maintenance types of each area type (mapping approved by Kusai). The server
 * checks the same mapping (`MAINTENANCE_TYPES_BY_AREA`); this only keeps the forms short.
 */
export const MAINTENANCE_TYPES_BY_AREA: Record<AreaType, readonly MaintenanceType[]> = {
  HALI_SAHA: ['BICME', 'HAVALANDIRMA', 'GUBRELEME', 'SULAMA', 'CIM_EKIMI', 'ILACLAMA'],
  TENIS: ['ZEMIN_TEMIZLIGI', 'CIZGI_ZEMIN_BOYAMA', 'FILE_KONTROLU'],
  BASKETBOL: ['ZEMIN_TEMIZLIGI', 'CIZGI_ZEMIN_BOYAMA', 'POTA_KONTROLU'],
  VOLEYBOL: ['ZEMIN_TEMIZLIGI', 'CIZGI_ZEMIN_BOYAMA', 'FILE_KONTROLU'],
  YUZME_HAVUZU: ['SU_ANALIZI', 'FILTRE_TEMIZLIGI', 'HIJYEN_DEZENFEKSIYON'],
  FITNESS: ['CIHAZ_BAKIMI', 'HIJYEN_DEZENFEKSIYON'],
  SOYUNMA_ODASI: SUPPORT_AREA_MAINTENANCE,
  DUS: SUPPORT_AREA_MAINTENANCE,
  ORTAK_ALAN: SUPPORT_AREA_MAINTENANCE,
}

/**
 * The types to offer for an area (none while the area type is unknown). `keep` is an older plan's
 * own type, which stays selectable for that plan even if it no longer fits the area.
 */
export function maintenanceTypesFor(
  areaType: AreaType | undefined,
  keep?: MaintenanceType,
): MaintenanceType[] {
  const allowed = areaType ? [...MAINTENANCE_TYPES_BY_AREA[areaType]] : []
  return keep && !allowed.includes(keep) ? [keep, ...allowed] : allowed
}

export interface MaintenanceRecord {
  record_id: number
  plan_id: number | null
  facility_id: number | null
  facility_name: string | null
  equipment_id: number | null
  equipment_name: string | null
  serial_no: string | null
  /** A plan type code (BICME …) or a free type such as "Onarım" (FR-32). */
  maintenance_type: string
  maintenance_date: string
  materials_used: string | null
  duration_min: number | null
  notes: string | null
  performed_by: number
  performed_by_name: string
}

export interface RecordFilters {
  facilityId: number | ''
  maintenanceType: string
  dateFrom: string
  dateTo: string
  page: number
}

/** Record filters without a facility (Saha Detay adds its own facility). */
export const NO_RECORD_FILTERS: Omit<RecordFilters, 'facilityId'> = {
  maintenanceType: '',
  dateFrom: '',
  dateTo: '',
  page: 1,
}

export interface RecordBody {
  plan_id?: number
  facility_id?: number
  equipment_id?: number
  maintenance_type: string
  maintenance_date: string
  materials_used?: string
  duration_min?: number
  notes?: string
}

export interface RecordCreated {
  record: MaintenanceRecord
  plan: MaintenancePlan | null
}

/** A serial-numbered unit from Lina's inventory (GET /equipment, api-contracts §4). */
export interface SerialUnit {
  equipment_id: number
  name: string
  serial_no: string | null
}

export const maintenanceKeys = {
  all: ['maintenance'] as const,
  plans: (filters: PlanFilters) => ['maintenance', 'plans', filters] as const,
  records: (filters: RecordFilters) => ['maintenance', 'records', filters] as const,
  serialUnits: ['maintenance', 'serial-units'] as const,
}

export const maintenanceApi = {
  listPlans: (
    { facilityId, maintenanceType, active, dueSoon, page }: PlanFilters,
    signal?: AbortSignal,
  ) =>
    api.get<Page<MaintenancePlan>>(
      '/maintenance-plans',
      {
        facility_id: facilityId,
        maintenance_type: maintenanceType,
        is_active: active,
        due_within_days: dueSoon ? 3 : undefined,
        page,
        page_size: PAGE_SIZE,
      },
      { signal },
    ),
  createPlan: (body: PlanBody) => api.post<MaintenancePlan>('/maintenance-plans', body),
  updatePlan: (id: number, body: PlanUpdateBody) =>
    api.patch<MaintenancePlan>(`/maintenance-plans/${id}`, body),
  listRecords: (
    { facilityId, maintenanceType, dateFrom, dateTo, page }: RecordFilters,
    signal?: AbortSignal,
  ) =>
    api.get<Page<MaintenanceRecord>>(
      '/maintenance-records',
      {
        facility_id: facilityId,
        maintenance_type: maintenanceType,
        date_from: dateFrom,
        date_to: dateTo,
        page,
        page_size: PAGE_SIZE,
      },
      { signal },
    ),
  createRecord: (body: RecordBody) => api.post<RecordCreated>('/maintenance-records', body),
  /** Serial-numbered units for FR-32 records (Lina's list, at most 100). */
  serialUnits: (signal?: AbortSignal) =>
    api.get<Page<SerialUnit>>(
      '/equipment',
      { track_type: 'SERINO', status: 'AKTIF', page: 1, page_size: 100 },
      { signal },
    ),
}

/** "BICME" → "Biçme"; a free type ("Onarım") is shown as written. */
export function recordTypeLabel(type: string): string {
  return (MAINTENANCE_TYPES as readonly string[]).includes(type)
    ? maintenanceTypeLabel[type as MaintenanceType]
    : type
}
