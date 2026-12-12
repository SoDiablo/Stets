/**
 * /categories and /equipment (api-contracts §4). Owner: Lina (Linassar).
 * [L2] #10 categories, [L3] #11 equipment. No delete: categories are never deleted (team policy
 * P-04) and products are made passive instead (FR-06).
 */
import { api, type Page } from '../../shared/api/client'
import type { EquipmentStatus, StockState, TrackType } from '../../shared/labels/tr'

export type { EquipmentStatus, StockState, TrackType }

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

export interface EquipmentFilters {
  page: number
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
}

export const categoriesApi = {
  list: (signal?: AbortSignal) => api.get<Category[]>('/categories', undefined, { signal }),
  create: (body: CategoryBody) => api.post<Category>('/categories', body),
  update: (id: number, body: Partial<CategoryBody>) =>
    api.patch<Category>(`/categories/${id}`, body),
}

export const equipmentApi = {
  list: ({ page }: EquipmentFilters, signal?: AbortSignal) =>
    api.get<Page<Equipment>>('/equipment', { page, page_size: PAGE_SIZE }, { signal }),
  get: (id: number, signal?: AbortSignal) =>
    api.get<Equipment>(`/equipment/${id}`, undefined, { signal }),
  create: (body: EquipmentCreateBody) => api.post<Equipment>('/equipment', body),
  update: (id: number, body: Partial<EquipmentUpdateBody>) =>
    api.patch<Equipment>(`/equipment/${id}`, body),
  setStatus: (id: number, status: 'AKTIF' | 'PASIF') =>
    api.patch<Equipment>(`/equipment/${id}/status`, { status }),
}
