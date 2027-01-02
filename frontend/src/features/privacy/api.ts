/** KVKK (#178): the public notice, the member's own data, the Yönetici's erasure requests. */
import { queryOptions } from '@tanstack/react-query'
import { api, type Page } from '../../shared/api/client'

/** The published text version and who is responsible for the data. */
export interface PrivacyNotice {
  version: string
  controller_name: string
  controller_address: string
  controller_email: string
}

export type ControllerBody = Omit<PrivacyNotice, 'version'>

export type ErasureStatus = 'BEKLIYOR' | 'ONAYLANDI' | 'REDDEDILDI'

export interface ErasureInfo {
  status: ErasureStatus
  reason: string | null
  created_at: string
  decided_at: string | null
  decision_reason: string | null
}

export interface MyData {
  full_name: string
  email: string
  phone: string | null
  created_at: string
  privacy_notice_version: string | null
  privacy_notice_at: string | null
  /** A request cannot be approved while there is one. */
  open_assignments: number
  /** The newest one. */
  erasure_request: ErasureInfo | null
}

export interface ErasureRequest extends ErasureInfo {
  request_id: number
  member_user_id: number
  member_name: string
  decided_by_name: string | null
  open_assignments: number
}

export const privacyKeys = {
  notice: ['privacy', 'notice'] as const,
  myData: ['me', 'data'] as const,
  requests: ['privacy', 'requests'] as const,
  requestList: (status: ErasureStatus | '', page: number) =>
    ['privacy', 'requests', status, page] as const,
}

export const privacyApi = {
  updateController: (body: ControllerBody) => api.patch<PrivacyNotice>('/privacy/settings', body),
  confirmNotice: (version: string) => api.post<void>('/me/privacy-notice', { version }),
  myData: (signal?: AbortSignal) => api.get<MyData>('/me/data', undefined, { signal }),
  exportMyData: (format: 'pdf' | 'json') =>
    api.download('/me/data/export', { format }, `verilerim.${format}`),
  requestErasure: (reason: string) =>
    api.post<MyData>('/me/erasure-requests', { reason: reason || null }),
  requests: (status: ErasureStatus | '', page: number, signal?: AbortSignal) =>
    api.get<Page<ErasureRequest>>(
      '/privacy/erasure-requests',
      { status, page, page_size: 20 },
      { signal },
    ),
  decide: (requestId: number, decision: 'approve' | 'reject', reason: string) =>
    api.post<ErasureRequest>(`/privacy/erasure-requests/${requestId}/${decision}`, {
      reason: reason || null,
    }),
}

/** Used by the texts, the registration, the first login and the settings card. */
export const noticeQuery = queryOptions({
  queryKey: privacyKeys.notice,
  queryFn: ({ signal }) => api.get<PrivacyNotice>('/privacy/notice', undefined, { signal }),
})
