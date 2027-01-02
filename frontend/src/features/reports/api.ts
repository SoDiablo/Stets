/**
 * Raporlar (UI-4): read-only data for the report tabs. Owner: Kusai (SoDiablo).
 *
 * Every tab reads a list endpoint (GET only; this screen never writes): the existing ones, and
 * /reports/reservations and /reports/subscriptions for Randevular and Abonelikler (P3-L5). "PDF" and
 * "Excel" download the same rows (every page) from /reports/{type}/export (FR-41), with the
 * filters of the tab.
 */
import { api, type DownloadedFile, type Page } from '../../shared/api/client'
import type {
  AssignmentStatus,
  PaymentStatus,
  ReservationStatus,
  RoleName,
  StockState,
  SubscriptionState,
  SubscriptionType,
} from '../../shared/labels/tr'
import type { Assignment, Person } from '../assignments/api'
import type { Facility } from '../facilities/api'
import type { Category, Equipment, MovementType, StockMovement } from '../inventory/api'
import type { MaintenanceRecord } from '../maintenance/api'

export type { Assignment, Category, Equipment, Facility, MaintenanceRecord, Person, StockMovement }

export const PAGE_SIZE = 20
/** Filter option lists (products, persons, facilities): one page of at most 100. */
const OPTION_PAGE = { page: 1, page_size: 100 }

export type ReportTab =
  'stok' | 'hareketler' | 'zimmetler' | 'bakim' | 'randevular' | 'abonelikler' | 'tahsilat'

/**
 * Which role sees which tab. Follows permissions.ts and the backend readers: stock and
 * assignments are Yönetici + Depo Sorumlusu, the others are Yönetici + Teknik Personel.
 */
export const REPORT_TABS: readonly { key: ReportTab; label: string; roles: readonly RoleName[] }[] =
  [
    { key: 'stok', label: 'Stok Durumu', roles: ['YONETICI', 'DEPO_SORUMLUSU'] },
    { key: 'hareketler', label: 'Stok Hareketleri', roles: ['YONETICI', 'DEPO_SORUMLUSU'] },
    { key: 'zimmetler', label: 'Zimmetler', roles: ['YONETICI', 'DEPO_SORUMLUSU'] },
    { key: 'bakim', label: 'Bakım', roles: ['YONETICI', 'TEKNIK_PERSONEL'] },
    { key: 'randevular', label: 'Randevular', roles: ['YONETICI', 'TEKNIK_PERSONEL'] },
    { key: 'abonelikler', label: 'Abonelikler', roles: ['YONETICI', 'TEKNIK_PERSONEL'] },
    { key: 'tahsilat', label: 'Tahsilat', roles: ['YONETICI', 'TEKNIK_PERSONEL'] },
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

export interface ReservationReportFilters {
  date_from: string
  date_to: string
  facility_id: string
  status: ReservationStatus | ''
  page: number
}

export interface SubscriptionReportFilters {
  subscription_type: SubscriptionType | ''
  state: SubscriptionState | ''
  payment_status: PaymentStatus | ''
  ends_from: string
  ends_to: string
  page: number
}

export interface ReservationReportRow {
  reservation_id: number
  facility_name: string
  member_name: string
  starts_at: string
  ends_at: string
  status: ReservationStatus
}

export interface SubscriptionReportRow {
  subscription_id: number
  member_name: string
  subscription_type: SubscriptionType
  facility_name: string | null
  starts_on: string
  ends_on: string
  /** Paket only. */
  remaining_hours: number | null
  state: SubscriptionState
  payment_status: PaymentStatus
}

/** One month of Tahsilat (#182). */
export interface CollectionReportRow {
  /** Its first day, "2027-01-01". */
  month: string
  cash: string
  card: string
  transfer: string
  collected: string
  /** Still owed for the open subscriptions that began in this month. */
  outstanding: string
}

export const reportKeys = {
  all: ['reports'] as const,
  stock: (filters: StockFilters) => ['reports', 'stock', filters] as const,
  movements: (filters: MovementReportFilters) => ['reports', 'movements', filters] as const,
  assignments: (filters: AssignmentReportFilters) => ['reports', 'assignments', filters] as const,
  maintenance: (filters: MaintenanceReportFilters) => ['reports', 'maintenance', filters] as const,
  reservations: (filters: ReservationReportFilters) =>
    ['reports', 'reservations', filters] as const,
  subscriptions: (filters: SubscriptionReportFilters) =>
    ['reports', 'subscriptions', filters] as const,
  collections: (page: number) => ['reports', 'collections', page] as const,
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
  reservations: (filters: ReservationReportFilters, signal?: AbortSignal) =>
    api.get<Page<ReservationReportRow>>(
      '/reports/reservations',
      { ...filters, page_size: PAGE_SIZE },
      { signal },
    ),
  subscriptions: (filters: SubscriptionReportFilters, signal?: AbortSignal) =>
    api.get<Page<SubscriptionReportRow>>(
      '/reports/subscriptions',
      { ...filters, page_size: PAGE_SIZE },
      { signal },
    ),
  collections: (page: number, signal?: AbortSignal) =>
    api.get<Page<CollectionReportRow>>(
      '/reports/collections',
      { page, page_size: PAGE_SIZE },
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

export type ExportFormat = 'pdf' | 'xlsx'

/** Backend report type of each tab (api-contracts §3.2). */
export const EXPORT_TYPES: Record<ReportTab | 'odemeler', string> = {
  stok: 'stock-status',
  hareketler: 'stock-movements',
  zimmetler: 'equipment-usage',
  bakim: 'maintenance',
  randevular: 'reservations',
  abonelikler: 'subscriptions',
  tahsilat: 'collections',
  odemeler: 'payments', // no tab: the Ödemeler page (#175)
}

type ExportFilters = Record<string, string>

/** The filters a tab sends to its export: everything but the page and the category of
 * Stok Hareketleri (which only narrows the product select). */
export const exportFilters = {
  stok: ({ q, category_id, stock_state }: StockFilters): ExportFilters => ({
    q,
    category_id,
    stock_state,
  }),
  hareketler: ({
    date_from,
    date_to,
    equipment_id,
    movement_type,
  }: MovementReportFilters): ExportFilters => ({ date_from, date_to, equipment_id, movement_type }),
  zimmetler: ({
    date_from,
    date_to,
    person_id,
    status,
  }: AssignmentReportFilters): ExportFilters => ({
    date_from,
    date_to,
    person_id,
    status,
  }),
  bakim: ({ date_from, date_to, facility_id }: MaintenanceReportFilters): ExportFilters => ({
    date_from,
    date_to,
    facility_id,
  }),
  randevular: ({
    date_from,
    date_to,
    facility_id,
    status,
  }: ReservationReportFilters): ExportFilters => ({ date_from, date_to, facility_id, status }),
  abonelikler: ({
    subscription_type,
    state,
    payment_status,
    ends_from,
    ends_to,
  }: SubscriptionReportFilters): ExportFilters => ({
    subscription_type,
    state,
    payment_status,
    ends_from,
    ends_to,
  }),
}

export function downloadReport(
  tab: keyof typeof EXPORT_TYPES,
  format: ExportFormat,
  filters: ExportFilters,
): Promise<DownloadedFile> {
  return api.download(
    `/reports/${EXPORT_TYPES[tab]}/export`,
    { ...filters, format },
    `rapor.${format}`,
  )
}

/** Hands a downloaded file to the browser ("Save as"). */
export function saveFile({ blob, fileName }: DownloadedFile): void {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = fileName
  document.body.append(link)
  link.click()
  link.remove()
  // Some browsers start reading the file only after click() returns.
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

/** "2026-12-01" > "2026-11-30": the range is backwards, so no request is sent. */
export function invalidRange(from: string, to: string): boolean {
  return from !== '' && to !== '' && from > to
}
