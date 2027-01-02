/**
 * /faults (api-contracts §6). Owner: Hilana (hilananassar) — [F5] #21, [F6] #22.
 * Fault reports are never deleted (team policy P-04).
 */
import { api, type Page } from '../../shared/api/client'
import type { FaultSeverity, FaultStatus } from '../../shared/labels/tr'

export type { FaultSeverity, FaultStatus }

export interface Fault {
  fault_id: number
  target: 'EKIPMAN' | 'SAHA'
  equipment_id: number | null
  equipment_name: string | null
  serial_no: string | null
  facility_id: number | null
  facility_name: string | null
  description: string
  severity: FaultSeverity
  affected_qty: number | null
  /** P3-Hi4 (#133): only for a changing-room fault. */
  room_fault_degree?: RoomFaultDegree | null
  status: FaultStatus
  reported_by: number
  reported_by_name: string
  reported_at: string
  resolved_at: string | null
  resolution_note: string | null
  scrap_requested_at: string | null
  /** UI-6 / F2: the scrap requests of this fault (every role sees the history). */
  scrap_requests?: ScrapRequest[]
  /**
   * P3-Hi4 (#133): only in the answer to a new Büyük changing-room fault — the open changing
   * rooms of the same sport area. Empty everywhere else.
   */
  alternative_rooms?: AlternativeRoom[]
  /**
   * P3-Hi4 (#133): only in the answer to a new Büyük room fault that closed the last open room —
   * the sport area was closed until the end of today and this many reservations were postponed.
   */
  postponed_count?: number | null
}

export interface AlternativeRoom {
  facility_id: number
  name: string
}

export interface FaultFilters {
  /** ACIKLAR: every fault that is not solved or scrapped (the number on the dashboard). */
  status: FaultStatus | 'ACIKLAR' | ''
  page: number
}

export interface FaultBody {
  equipment_id?: number
  facility_id?: number
  description: string
  severity: FaultSeverity
  affected_qty?: number
  /** P3-Hi4 (#133): required for a changing room, not sent for anything else. */
  room_fault_degree?: RoomFaultDegree
}

/** P3-Hi4 (#133): Küçük keeps a changing room open, Büyük closes it. */
export type RoomFaultDegree = 'KUCUK' | 'BUYUK'
export const ROOM_FAULT_DEGREES: readonly RoomFaultDegree[] = ['KUCUK', 'BUYUK']
export const roomFaultDegreeLabel: Record<RoomFaultDegree, string> = {
  KUCUK: 'Küçük (oda açık kalır)',
  BUYUK: 'Büyük (oda kapanır)',
}

export interface ScrapRequest {
  request_id: number
  fault_id: number
  equipment_id: number
  quantity: number
  reason: string
  requested_by: number
  requested_at: string
  status: 'BEKLIYOR' | 'ONAYLANDI' | 'REDDEDILDI'
  decided_by: number | null
  decided_at: string | null
  decision_note: string | null
  /** Names of the requester and of the user who decided - sent with every request (UI-6 / F2,
   * P3-L4), so no screen needs the Yönetici-only user list. */
  requested_by_name?: string | null
  decided_by_name?: string | null
}

export interface UnusableEquipment {
  equipment_id: number
  name: string
  category: { category_id: number; category_name: string }
  serial_no: string | null
  track_type: string
  status: string
  stock_qty: number
  faulty_qty: number
  open_fault_count: number
  reason: 'arizali' | 'hurdaya_ayrilmis' | 'pasif'
  fault_ids: number[]
  reported_at: string | null
}

/** The statuses a user moves a fault to (FR-34); Hurda only comes with the scrap approval. */
export type TransitionStatus = 'INCELEMEDE' | 'ONARIMDA' | 'COZULDU'

/** An item from Lina's equipment list (GET /equipment, api-contracts §4). */
export interface EquipmentOption {
  equipment_id: number
  name: string
  serial_no: string | null
  stock_qty: number
}

export const PAGE_SIZE = 20

export const FAULT_STATUSES: readonly FaultStatus[] = [
  'ACIK',
  'INCELEMEDE',
  'ONARIMDA',
  'COZULDU',
  'HURDA',
]
/** Highest first, as in the 9.6 wireframe. */
export const FAULT_SEVERITIES: readonly FaultSeverity[] = ['YUKSEK', 'ORTA', 'DUSUK']

/** FR-34: the next step from an open status, with the button text. */
export const NEXT_STEP: Partial<Record<FaultStatus, { to: TransitionStatus; label: string }>> = {
  ACIK: { to: 'INCELEMEDE', label: 'İncelemeye Al' },
  INCELEMEDE: { to: 'ONARIMDA', label: 'Onarıma Al' },
  ONARIMDA: { to: 'COZULDU', label: 'Çözüldü Olarak Kapat' },
}

export const faultKeys = {
  all: ['faults'] as const,
  list: (filters: FaultFilters) => ['faults', 'list', filters] as const,
  detail: (id: number) => ['faults', 'detail', id] as const,
  equipment: ['faults', 'equipment-options'] as const,
  scrapRequests: ['faults', 'scrap-requests'] as const,
  unusable: (filters: { q: string; reason: string; page: number }) =>
    ['faults', 'unusable', filters] as const,
  equipmentNames: ['faults', 'equipment-names'] as const,
}

/** id -> name, for the Ürün column of the scrap requests (UI-3). */
export type NameMap = Record<number, string>

function byId<Row>(rows: readonly Row[], id: (row: Row) => number, name: (row: Row) => string) {
  return Object.fromEntries(rows.map((row) => [id(row), name(row)])) as NameMap
}

export const faultsApi = {
  list: ({ status, page }: FaultFilters, signal?: AbortSignal) =>
    api.get<Page<Fault>>(
      '/faults',
      {
        ...(status === 'ACIKLAR' ? { open_only: true } : { status }),
        page,
        page_size: PAGE_SIZE,
      },
      { signal },
    ),
  get: (id: number, signal?: AbortSignal) => api.get<Fault>(`/faults/${id}`, undefined, { signal }),
  create: (body: FaultBody) => api.post<Fault>('/faults', body),
  transition: (id: number, to_status: TransitionStatus, note?: string) =>
    api.post<Fault>(`/faults/${id}/transitions`, note ? { to_status, note } : { to_status }),
  requestScrap: (id: number, quantity: number, reason: string) =>
    api.post<ScrapRequest>(`/faults/${id}/scrap-requests`, { quantity, reason }),
  scrapRequests: (status?: string, signal?: AbortSignal) =>
    api.get<ScrapRequest[]>('/faults/scrap-requests', { status }, { signal }),
  approveScrap: (id: number, note?: string) =>
    api.post<ScrapRequest>(`/faults/scrap-requests/${id}/approve`, note ? { note } : {}),
  rejectScrap: (id: number, note?: string) =>
    api.post<ScrapRequest>(`/faults/scrap-requests/${id}/reject`, note ? { note } : {}),
  /** Active equipment for the target select (Lina's list, at most 100). */
  equipment: (signal?: AbortSignal) =>
    api.get<Page<EquipmentOption>>(
      '/equipment',
      { status: 'AKTIF', page: 1, page_size: 100 },
      { signal },
    ),
  /** Names of every product, whatever its status (Lina's list, at most 100). */
  equipmentNames: async (signal?: AbortSignal) =>
    byId(
      (await api.get<Page<EquipmentOption>>('/equipment', { page: 1, page_size: 100 }, { signal }))
        .items,
      (item) => item.equipment_id,
      (item) => (item.serial_no ? `${item.name} (${item.serial_no})` : item.name),
    ),
  unusable: (filters: { q: string; reason: string; page: number }, signal?: AbortSignal) =>
    api.get<Page<UnusableEquipment>>(
      '/faults/unusable-equipment',
      {
        q: filters.q || undefined,
        reason: filters.reason || undefined,
        page: filters.page,
        page_size: PAGE_SIZE,
      },
      { signal },
    ),
}

/** "Saha 2" or "Futbol Topu (SN-1)" for lists and the detail. */
export function faultTargetName(fault: Fault): string {
  if (fault.target === 'SAHA') return fault.facility_name ?? '—'
  const name = fault.equipment_name ?? `Ekipman #${fault.equipment_id}`
  return fault.serial_no ? `${name} (${fault.serial_no})` : name
}
