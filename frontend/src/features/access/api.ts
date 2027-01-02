/** /access (P3-K4): gate codes, QR Okut, QR Oluştur, Kapı Okuyucu, staff access QR. */
import { api } from '../../shared/api/client'

export type AccessDirection = 'GIRIS' | 'CIKIS'
export const directionLabel: Record<AccessDirection, string> = { GIRIS: 'Giriş', CIKIS: 'Çıkış' }

export interface GatePoint {
  point_id: number
  created_at: string
}

export interface GateArea {
  facility_id: number
  name: string
  entry: GatePoint | null
  exit: GatePoint | null
}

export interface MemberQr {
  svg: string
  expires_in: number
}

export interface ScanResult {
  accepted: boolean
  reason: string | null
  direction: AccessDirection | null
  facility_name: string | null
  member_name: string | null
  /** At the gate reader only: who to compare with the photo. */
  member_user_id?: number | null
  member_phone?: string | null
}

/** A member who is inside now. */
export interface InsideMember {
  user_id: number
  full_name: string
  facility_name: string
  entered_at: string
}

export type AccessMethod = 'QR_OKUT' | 'QR_OLUSTUR' | 'ERISIM_QR'
export const methodLabel: Record<AccessMethod | 'PERSONEL' | 'OTOMATIK', string> = {
  QR_OKUT: 'QR Okut',
  QR_OLUSTUR: 'QR Oluştur',
  ERISIM_QR: "Erişim QR'ı",
  PERSONEL: 'Personel çıkışı',
  OTOMATIK: 'Otomatik çıkış',
}

/** One entry of the member and its exit; null = still inside. */
export interface Visit {
  visit_id: number
  facility_name: string
  entered_at: string
  entry_method: AccessMethod
  exited_at: string | null
  exit_method: keyof typeof methodLabel | null
}

export interface ReservationOption {
  reservation_id: number
  facility_name: string
  starts_at: string
  ends_at: string
}

export interface AccessPassBody {
  member_user_id: number
  max_uses: number
  reservation_id?: number
  valid_from?: string
  valid_until?: string
}

export interface AccessPass {
  pass_id: number
  member_name: string
  valid_from: string
  valid_until: string
  max_uses: number
  svg: string
}

export const accessKeys = {
  areas: ['access', 'areas'] as const,
  inside: ['access', 'inside'] as const,
  myQr: ['access', 'my-qr'] as const,
  myHistory: ['access', 'my-history'] as const,
  reservations: (userId: number) => ['access', 'reservations', userId] as const,
}

export const accessApi = {
  areas: (signal?: AbortSignal) => api.get<GateArea[]>('/access/areas', undefined, { signal }),
  createPoint: (facilityId: number, direction: AccessDirection) =>
    api.post<GatePoint>(`/access/areas/${facilityId}/points`, { direction }),
  pointsPdf: (facilityId: number) =>
    api.download(`/access/areas/${facilityId}/points/pdf`, undefined, 'kapi-kodlari.pdf'),
  myQr: (signal?: AbortSignal) => api.get<MemberQr>('/access/my-qr', undefined, { signal }),
  myHistory: (signal?: AbortSignal) =>
    api.get<Visit[]>('/access/my-history', undefined, { signal }),
  scanGate: (code: string) => api.post<ScanResult>('/access/scan', { code }),
  scanAtReader: (facilityId: number, direction: AccessDirection, code: string) =>
    api.post<ScanResult>('/access/reader/scan', { facility_id: facilityId, direction, code }),
  reservations: (userId: number, signal?: AbortSignal) =>
    api.get<ReservationOption[]>(`/access/members/${userId}/reservations`, undefined, { signal }),
  inside: (signal?: AbortSignal) =>
    api.get<InsideMember[]>('/access/inside', undefined, { signal }),
  staffExit: (userId: number) => api.post<void>(`/access/members/${userId}/exit`),
  createPass: (body: AccessPassBody) => api.post<AccessPass>('/access/passes', body),
  passPdf: (passId: number) =>
    api.download(`/access/passes/${passId}/pdf`, undefined, 'erisim-qr.pdf'),
}
