/**
 * Which roles may open which page (system-architecture §5 matrix and §6 routes). The sidebar
 * hides what a role cannot open and RequireRole guards the route. The backend check stays
 * authoritative; this only avoids showing dead ends.
 */
import type { RoleName } from './labels/tr'

/** Every role except the member (Üye). */
export const STAFF_ROLES: readonly RoleName[] = ['YONETICI', 'DEPO_SORUMLUSU', 'TEKNIK_PERSONEL']

export const PAGE_ROLES = {
  dashboard: STAFF_ROLES,
  stok: STAFF_ROLES, // Y read, D write, T read
  zimmet: ['YONETICI', 'DEPO_SORUMLUSU'], // D write, Y read
  sahalar: STAFF_ROLES,
  bakim: ['YONETICI', 'TEKNIK_PERSONEL'], // T write, Y read
  arizalar: STAFF_ROLES,
  raporlar: STAFF_ROLES, // each role sees its own report types
  randevular: ['YONETICI', 'TEKNIK_PERSONEL'], // reservations of every member (P3-H1)
  ekipmanTalepleri: ['YONETICI', 'DEPO_SORUMLUSU'], // equipment of reservations (P3-H3)
  uyeler: ['YONETICI', 'TEKNIK_PERSONEL'],
  abonelikler: ['YONETICI', 'TEKNIK_PERSONEL'], // subscriptions of every member (P3-L1)
  planlar: ['YONETICI', 'TEKNIK_PERSONEL'], // plan cards and prices (#175)
  odemeler: ['YONETICI', 'TEKNIK_PERSONEL'], // payments of every member (#175)
  kapilar: ['YONETICI', 'TEKNIK_PERSONEL'], // gate codes and gate reader (P3-K4)
  kullanicilar: ['YONETICI'],
  denetim: ['YONETICI'],
  kvkkTalepleri: ['YONETICI'], // erasure requests (#178)
  ayarlar: [...STAFF_ROLES, 'UYE'],
  // Member screens (P3-K2)
  randevularim: ['UYE'],
  aboneligim: ['UYE'],
  qrOkut: ['UYE'],
  qrOlustur: ['UYE'],
  bildirimlerim: ['UYE'],
  verilerim: ['UYE'], // own data (#178)
} as const satisfies Record<string, readonly RoleName[]>

export type PageKey = keyof typeof PAGE_ROLES

export function canOpen(page: PageKey, role: RoleName | undefined): boolean {
  return role !== undefined && (PAGE_ROLES[page] as readonly RoleName[]).includes(role)
}
