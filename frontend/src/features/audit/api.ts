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
}

export interface AuditFilters {
  action: string
  entity_type: string
  page: number
}

export const auditKeys = {
  list: (filters: AuditFilters) => ['audit-logs', filters] as const,
}

export const auditApi = {
  list: (filters: AuditFilters, signal?: AbortSignal) =>
    api.get<Page<AuditLog>>(
      '/audit-logs',
      {
        action: filters.action || undefined,
        entity_type: filters.entity_type || undefined,
        page: filters.page,
        page_size: 20,
      },
      { signal },
    ),
}
