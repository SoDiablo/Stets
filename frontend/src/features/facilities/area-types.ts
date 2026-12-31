/**
 * Area types of P3-Hi1 (#130) — codes match `facilities.area_type` (P3-F0).
 * Owner: Hilana (hilananassar).
 *
 * The Turkish labels live here until it is agreed whether they move to the shared
 * `shared/labels/tr.ts` (Kusai's file); moving them only changes the import.
 */
export type SportAreaType =
  'HALI_SAHA' | 'BASKETBOL' | 'TENIS' | 'VOLEYBOL' | 'YUZME_HAVUZU' | 'FITNESS'
export type SupportAreaType = 'SOYUNMA_ODASI' | 'DUS' | 'ORTAK_ALAN'
export type AreaType = SportAreaType | SupportAreaType

/** Reservable sport areas, in form order. */
export const SPORT_AREA_TYPES: readonly SportAreaType[] = [
  'HALI_SAHA',
  'BASKETBOL',
  'TENIS',
  'VOLEYBOL',
  'YUZME_HAVUZU',
  'FITNESS',
]

/** Support areas: each is linked to one sport area. */
export const SUPPORT_AREA_TYPES: readonly SupportAreaType[] = ['SOYUNMA_ODASI', 'DUS', 'ORTAK_ALAN']

export const AREA_TYPES: readonly AreaType[] = [...SPORT_AREA_TYPES, ...SUPPORT_AREA_TYPES]

export const areaTypeLabel: Record<AreaType, string> = {
  HALI_SAHA: 'Halı Saha',
  BASKETBOL: 'Basketbol',
  TENIS: 'Tenis',
  VOLEYBOL: 'Voleybol',
  YUZME_HAVUZU: 'Yüzme Havuzu',
  FITNESS: 'Fitness',
  SOYUNMA_ODASI: 'Soyunma Odası',
  DUS: 'Duş',
  ORTAK_ALAN: 'Ortak Alan',
}

export function isSupportArea(type: string): type is SupportAreaType {
  return (SUPPORT_AREA_TYPES as readonly string[]).includes(type)
}

export function isAreaType(type: string): type is AreaType {
  return (AREA_TYPES as readonly string[]).includes(type)
}
