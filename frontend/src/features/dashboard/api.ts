/**
 * GET /dashboard/summary (api-contracts §3.1 + overdue_maintenance). Owner: Kusai — K1.
 * A count is `null` while the module that provides it is not ready yet.
 */
import { api } from '../../shared/api/client'
import type { AlertType } from '../../shared/labels/tr'

export interface RecentAlert {
  alert_id: number
  alert_type: AlertType
  message: string
  entity_type: string
  entity_id: number | null
  is_read: boolean
  created_at: string
}

/** Proje 3 counts (P3-K5). The server leaves out a count the role may not see. */
export interface RoleCounts {
  todays_reservations?: number | null
  inside_now?: number | null
  payment_pending?: number | null
  postponed_reservations?: number | null
  pending_equipment_requests?: number | null
}

export interface DashboardSummary {
  total_products: number | null
  total_quantity: number | null
  low_stock_products: number | null
  active_assignments: number | null
  overdue_assignments: number | null
  open_faults: number | null
  upcoming_maintenance: number | null
  overdue_maintenance: number | null
  role_counts: RoleCounts
  recent_alerts: RecentAlert[]
}

export const dashboardKeys = {
  summary: ['dashboard', 'summary'] as const,
}

export const dashboardApi = {
  summary: (signal?: AbortSignal) =>
    api.get<DashboardSummary>('/dashboard/summary', undefined, { signal }),
}
