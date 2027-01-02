/**
 * /categories and /equipment (api-contracts §4). Owner: Lina (Linassar).
 * [L2] #10 categories, [L3] #11 equipment. No delete: categories are never deleted (team policy
 * P-04) and products are made passive instead (FR-06).
 */
import { api, type Page } from '../../shared/api/client'
import type { EquipmentStatus, MovementType, StockState, TrackType } from '../../shared/labels/tr'

export type { EquipmentStatus, MovementType, StockState, TrackType }

export interface Category {
  category_id: number
  category_name: string
  description: string | null
}

export interface CategoryBody {
  category_name: string
  description: string | null
}

/** Equipment object of api-contracts §4. Assigned quantities are never part of it. */
export interface Equipment {
  equipment_id: number
  name: string
  category: { category_id: number; category_name: string }
  track_type: TrackType
  serial_no: string | null
  unit: string
  /** Usable stock in the warehouse (D-04). */
  stock_qty: number
  min_stock: number
  /** Units held as faulty, never counted as usable. */
  faulty_qty: number
  stock_state: StockState
  status: EquipmentStatus
  has_open_low_stock_alert: boolean
}

export interface EquipmentCreateBody {
  name: string
  category_id: number
  track_type: TrackType
  serial_no: string | null
  unit: string
  min_stock: number
  initial_qty: number
}

/** PATCH /equipment/{id}: never the stock, the track type or the serial number (FR-06). */
export interface EquipmentUpdateBody {
  name: string
  category_id: number
  unit: string
  min_stock: number
}

/** Ürün / Stok Listesi filters (FR-11); empty text = no filter. */
export interface EquipmentFilters {
  page: number
  /** Product or category name; Turkish case rules are applied by the backend (D-27). */
  q: string
  category_id: string
  /** AZALAN: at or below the minimum, TUKENDI included (the number on the dashboard). */
  stock_state: StockState | 'AZALAN' | ''
  /** Passive and scrapped products too. */
  passive: boolean
}

/** Order of the stock states in the "Tüm Durumlar" filter (design reference 9.3). */
export const STOCK_STATES: readonly StockState[] = ['YETERLI', 'DUSUK', 'TUKENDI']

/** Only these three are entered by hand; the others come from assignments and faults. */
export type ManualMovementType = Extract<MovementType, 'GIRIS' | 'CIKIS' | 'DUZELTME'>
export type MovementDirection = 'ARTI' | 'EKSI'

/** One stock movement (FR-08): date, quantity, user, note. */
export interface StockMovement {
  movement_id: number
  equipment_id: number
  equipment_name: string
  unit: string
  movement_type: MovementType
  direction: MovementDirection | null
  quantity: number
  movement_date: string
  user_id: number
  user_name: string
  note: string | null
  assignment_id: number | null
  fault_id: number | null
}

export interface StockMovementBody {
  equipment_id: number
  movement_type: ManualMovementType
  quantity: number
  direction: MovementDirection | null
  note: string | null
}

export interface StockMovementResult {
  movement: StockMovement
  equipment: Equipment
}

export interface MovementFilters {
  page: number
  movement_type: MovementType | ''
  date_from: string
  date_to: string
}

export const PAGE_SIZE = 20

/** The serial-numbered unit is always counted in this unit (D-12). */
export const SERIAL_UNIT = 'adet'

export const inventoryKeys = {
  all: ['inventory'] as const,
  categories: ['inventory', 'categories'] as const,
  equipment: ['inventory', 'equipment'] as const,
  equipmentList: (filters: EquipmentFilters) =>
    ['inventory', 'equipment', 'list', filters] as const,
  equipmentDetail: (id: number) => ['inventory', 'equipment', 'detail', id] as const,
  movements: ['inventory', 'movements'] as const,
  movementList: (filters: MovementFilters) => ['inventory', 'movements', 'all', filters] as const,
  equipmentMovements: (id: number, filters: MovementFilters) =>
    ['inventory', 'movements', 'equipment', id, filters] as const,
}

function movementQuery({ page, movement_type, date_from, date_to }: MovementFilters) {
  return {
    page,
    page_size: PAGE_SIZE,
    movement_type: movement_type || undefined,
    date_from: date_from || undefined,
    date_to: date_to || undefined,
  }
}

export const categoriesApi = {
  list: (signal?: AbortSignal) => api.get<Category[]>('/categories', undefined, { signal }),
  create: (body: CategoryBody) => api.post<Category>('/categories', body),
  update: (id: number, body: Partial<CategoryBody>) =>
    api.patch<Category>(`/categories/${id}`, body),
}

export const equipmentApi = {
  list: ({ page, q, category_id, stock_state, passive }: EquipmentFilters, signal?: AbortSignal) =>
    api.get<Page<Equipment>>(
      '/equipment',
      {
        page,
        page_size: PAGE_SIZE,
        q: q || undefined,
        category_id: category_id || undefined,
        stock_state: (stock_state !== 'AZALAN' && stock_state) || undefined,
        low_stock: stock_state === 'AZALAN' || undefined,
        status: passive ? undefined : 'AKTIF',
      },
      { signal },
    ),
  get: (id: number, signal?: AbortSignal) =>
    api.get<Equipment>(`/equipment/${id}`, undefined, { signal }),
  create: (body: EquipmentCreateBody) => api.post<Equipment>('/equipment', body),
  update: (id: number, body: Partial<EquipmentUpdateBody>) =>
    api.patch<Equipment>(`/equipment/${id}`, body),
  setStatus: (id: number, status: 'AKTIF' | 'PASIF') =>
    api.patch<Equipment>(`/equipment/${id}/status`, { status }),
}

export const movementsApi = {
  list: (filters: MovementFilters, signal?: AbortSignal) =>
    api.get<Page<StockMovement>>('/stock-movements', movementQuery(filters), { signal }),
  forEquipment: (id: number, filters: MovementFilters, signal?: AbortSignal) =>
    api.get<Page<StockMovement>>(`/equipment/${id}/movements`, movementQuery(filters), { signal }),
  create: (body: StockMovementBody) => api.post<StockMovementResult>('/stock-movements', body),
}
