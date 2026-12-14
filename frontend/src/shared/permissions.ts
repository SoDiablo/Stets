/**
 * Which roles may open which page (system-architecture §5 matrix and §6 routes). The sidebar
 * hides what a role cannot open and RequireRole guards the route. The backend check stays
 * authoritative; this only avoids showing dead ends.
 */
import type { RoleName } from './labels/tr'

export const ALL_ROLES: readonly RoleName[] = ['YONETICI', 'DEPO_SORUMLUSU', 'TEKNIK_PERSONEL']

export const PAGE_ROLES = {
  dashboard: ALL_ROLES,
  stok: ALL_ROLES, // Y read, D write, T read
  zimmet: ['YONETICI', 'DEPO_SORUMLUSU'], // D write, Y read
  sahalar: ALL_ROLES,
  bakim: ['YONETICI', 'TEKNIK_PERSONEL'], // T write, Y read
  arizalar: ALL_ROLES,
  raporlar: ALL_ROLES, // each role sees its own report types
  kullanicilar: ['YONETICI'],
  denetim: ['YONETICI'],
  ayarlar: ALL_ROLES,
} as const satisfies Record<string, readonly RoleName[]>

export type PageKey = keyof typeof PAGE_ROLES

export function canOpen(page: PageKey, role: RoleName | undefined): boolean {
  return role !== undefined && (PAGE_ROLES[page] as readonly RoleName[]).includes(role)
}
