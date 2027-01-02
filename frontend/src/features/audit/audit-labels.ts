/**
 * Readable audit rows (UI-2): Turkish action names, a colour family per action, Turkish entity
 * names and "Miktar: 1 · Ekipman: Futbol Topu" details. Never shows raw JSON; the English
 * action code is only in the badge tooltip.
 */
import { formatDate, formatDateTime, formatMoney, formatNumber } from '../../shared/format'
import {
  equipmentStatusLabel,
  facilityStatusLabel,
  faultSeverityLabel,
  faultStatusLabel,
  maintenanceTypeLabel,
  movementTypeLabel,
  paymentMethodLabel,
  paymentStatusLabel,
  personTypeLabel,
  returnConditionLabel,
  roleLabel,
  subscriptionTypeLabel,
  trackTypeLabel,
} from '../../shared/labels/tr'
import { areaTypeLabel } from '../facilities/area-types'
import { WEEKDAYS } from '../subscriptions/labels'
import { EMPTY_NAMES, type AuditLog, type NameBook } from './api'

/** Every action the backend writes (backend app/core/audit.py AuditAction), in menu order. */
export const ACTION_LABELS: Record<string, string> = {
  LOGIN_SUCCESS: 'Giriş başarılı',
  LOGIN_FAILED: 'Giriş başarısız',
  ACCOUNT_LOCKED: 'Hesap kilitlendi',
  LOGOUT: 'Çıkış yapıldı',
  PASSWORD_CHANGED: 'Parola değiştirildi',
  PASSWORD_RESET: 'Parola sıfırlandı',
  USER_CREATED: 'Kullanıcı oluşturuldu',
  USER_UPDATED: 'Kullanıcı güncellendi',
  USER_ROLE_CHANGED: 'Kullanıcı rolü değişti',
  USER_STATUS_CHANGED: 'Kullanıcı durumu değişti',
  EQUIPMENT_CREATED: 'Ürün oluşturuldu',
  EQUIPMENT_UPDATED: 'Ürün güncellendi',
  EQUIPMENT_STATUS_CHANGED: 'Ürün durumu değişti',
  STOCK_MOVEMENT_CREATED: 'Stok hareketi oluşturuldu',
  PERSON_CREATED: 'Kişi eklendi',
  PERSON_UPDATED: 'Kişi güncellendi',
  ASSIGNMENT_CREATED: 'Zimmet oluşturuldu',
  ASSIGNMENT_RETURNED: 'Zimmet iade edildi',
  ASSIGNMENT_LOST: 'Zimmet kayıp bildirildi',
  ASSIGNMENT_EXCEPTION_GRANTED: 'Zimmet istisnası verildi',
  RESERVATION_CREATED: 'Randevu oluşturuldu',
  RESERVATION_CANCELLED: 'Randevu iptal edildi',
  RESERVATION_POSTPONED: 'Randevu ertelendi',
  EQUIPMENT_REQUEST_ASSIGNED: 'Ekipman talebi onaylandı',
  EQUIPMENT_REQUEST_REJECTED: 'Ekipman talebi reddedildi',
  EQUIPMENT_LIMIT_CHANGED: 'Azami ekipman adedi değişti',
  FACILITY_CREATED: 'Saha oluşturuldu',
  FACILITY_UPDATED: 'Saha güncellendi',
  FACILITY_STATUS_CHANGED: 'Saha durumu değişti',
  MAINTENANCE_PLAN_CREATED: 'Bakım planı oluşturuldu',
  MAINTENANCE_RECORDED: 'Bakım kaydedildi',
  FAULT_REPORTED: 'Arıza bildirildi',
  FAULT_STATUS_CHANGED: 'Arıza durumu değişti',
  FAULT_SCRAP_REQUESTED: 'Hurda talep edildi',
  FAULT_SCRAPPED: 'Hurdaya ayrıldı',
  ACCESS_POINT_CREATED: 'Kapı kodu oluşturuldu',
  ACCESS_PASS_CREATED: "Erişim QR'ı oluşturuldu",
  ACCESS_PASS_USED: "Erişim QR'ı kullanıldı",
  ACCESS_ENTRY_CLOSED: 'Çıkış okutulmadan yapıldı',
  SUBSCRIPTION_CREATED: 'Abonelik tanımlandı',
  SUBSCRIPTION_PAYMENT_MARKED: 'Abonelik ödemesi alındı',
  SUBSCRIPTION_CLOSED: 'Abonelik kapandı',
  SUBSCRIPTION_RENEWAL_REQUESTED: 'Abonelik yenilendi',
  SUBSCRIPTION_PLAN_CREATED: 'Abonelik planı eklendi',
  SUBSCRIPTION_PLAN_UPDATED: 'Abonelik planı güncellendi',
  SUBSCRIPTION_PRICE_CHANGED: 'Abonelik fiyatı değişti',
  SUBSCRIPTION_PAYMENT_RECORDED: 'Ödeme kaydedildi',
  SUBSCRIPTION_PAYMENT_CORRECTED: 'Ödeme düzeltildi',
  SUBSCRIPTION_PAYMENT_LATE: 'Ödeme gecikti',
  SUBSCRIPTION_NOTE_ADDED: 'Abonelik notu eklendi',
  RECORD_DELETED: 'Kullanılmamış kayıt silindi',
  PRIVACY_SETTINGS_CHANGED: 'KVKK bilgileri değişti',
  ERASURE_REQUESTED: 'KVKK silme talebi',
  ERASURE_REJECTED: 'KVKK talebi reddedildi',
  USER_ANONYMIZED: 'Üye anonimleştirildi',
  MEMBER_PHOTO_ADDED: 'Üye fotoğrafı eklendi',
  MEMBER_PHOTO_CHANGED: 'Üye fotoğrafı değişti',
  MEMBER_PHOTO_REMOVED: 'Üye fotoğrafı kaldırıldı',
}

export function actionLabel(action: string): string {
  return ACTION_LABELS[action] ?? 'Diğer işlem'
}

/**
 * Colour family of an action badge: login neutral, failed login red, stock blue, assignment
 * purple, scrap orange, status change teal (UI-2).
 */
export type ActionKind = 'neutral' | 'danger' | 'stock' | 'assignment' | 'scrap' | 'status'

export function actionKind(log: Pick<AuditLog, 'action' | 'details'>): ActionKind {
  const { action, details } = log
  if (action === 'LOGIN_FAILED' || action === 'ACCOUNT_LOCKED') return 'danger'
  if (action === 'RECORD_DELETED' || action === 'USER_ANONYMIZED') return 'danger'
  if (action.startsWith('FAULT_SCRAP') || details?.movement_type === 'HURDA') return 'scrap'
  if (action === 'EQUIPMENT_STATUS_CHANGED' && details?.new === 'HURDA') return 'scrap'
  if (action.endsWith('_STATUS_CHANGED') || action === 'USER_ROLE_CHANGED') return 'status'
  if (action.startsWith('SUBSCRIPTION_PAYMENT_')) return 'status'
  if (action === 'STOCK_MOVEMENT_CREATED' || action.startsWith('EQUIPMENT_')) return 'stock'
  if (action.startsWith('ASSIGNMENT_') || action.startsWith('PERSON_')) return 'assignment'
  return 'neutral'
}

/** Turkish name of a kind of record, for "Zimmet #7". */
const ENTITY_NOUN: Record<string, string> = {
  user: 'Kullanıcı',
  person: 'Kişi',
  equipment: 'Ürün',
  stock_movement: 'Stok hareketi',
  assignment: 'Zimmet',
  facility: 'Saha',
  fault_report: 'Arıza',
  maintenance_plan: 'Bakım planı',
  maintenance_record: 'Bakım kaydı',
  access_point: 'Kapı kodu',
  access_pass: "Erişim QR'ı",
  access_log: 'Geçiş kaydı',
  reservation: 'Randevu',
  equipment_request: 'Ekipman talebi',
  area_equipment_limit: 'Azami ekipman adedi',
  subscription: 'Abonelik',
  subscription_plan: 'Abonelik planı',
  category: 'Kategori',
  facility_closure: 'Kapanış',
  erasure_request: 'KVKK talebi',
  privacy_settings: 'KVKK bilgileri',
}

/** Page of a record, where the app has one. */
const ENTITY_PATH: Record<string, (id: number) => string> = {
  person: (id) => `/zimmet/kisiler/${id}`,
  equipment: (id) => `/stok/urunler/${id}`,
  facility: (id) => `/sahalar/${id}`,
}

export interface EntityText {
  text: string
  to?: string
}

/** Which name list an entity type or a details key reads. */
const ENTITY_BOOK: Record<string, keyof NameBook> = {
  user: 'user',
  person: 'person',
  equipment: 'equipment',
  facility: 'facility',
}
const DETAIL_BOOK: Record<string, keyof NameBook> = {
  person_id: 'person',
  equipment_id: 'equipment',
  facility_id: 'facility',
  category_id: 'category',
  member_user_id: 'user', // SUBSCRIPTION_CREATED (P3-L1)
}

/** "Ayşe Yılmaz", "Futbol Topu" (linked), "Stok hareketi #20", "Arıza #2". */
export function entityText(log: AuditLog, names: NameBook = EMPTY_NAMES): EntityText {
  const noun = ENTITY_NOUN[log.entity_type] ?? 'Kayıt'
  if (log.entity_id === null) return { text: noun }
  // A deleted record has no page any more; its name is in the details.
  if (log.action === 'RECORD_DELETED') {
    return { text: `${noun}: ${String(log.details?.name ?? `#${log.entity_id}`)}` }
  }
  const book = ENTITY_BOOK[log.entity_type]
  const name = log.entity_label || (book ? names[book][log.entity_id] : undefined)
  const text = name || `${noun} #${log.entity_id}`
  const path = ENTITY_PATH[log.entity_type]
  return path ? { text, to: path(log.entity_id) } : { text }
}

const KEY_LABELS: Record<string, string> = {
  quantity: 'Miktar',
  equipment_id: 'Ekipman',
  movement_type: 'Hareket',
  direction: 'Yön',
  reason: 'Neden',
  email: 'E-posta',
  fault_id: 'Arıza',
  assignment_id: 'Zimmet',
  person_id: 'Kişi',
  facility_id: 'Saha',
  category_id: 'Kategori',
  plan_id: 'Bakım planı',
  request_id: 'Hurda talebi',
  failed_attempts: 'Hatalı deneme',
  locked_until: 'Kilit bitişi',
  full_name: 'Ad soyad',
  person_type: 'Kişi türü',
  team_unit: 'Birim / Takım',
  phone: 'Telefon',
  is_active: 'Durum',
  return_condition: 'İade durumu',
  name: 'Ad',
  facility_type: 'Saha türü',
  surface_type: 'Zemin',
  capacity: 'Kapasite',
  location: 'Konum',
  severity: 'Önem',
  affected_qty: 'Etkilenen miktar',
  source: 'Kaynak',
  note: 'Not',
  description: 'Açıklama',
  maintenance_type: 'Bakım türü',
  period_days: 'Periyot (gün)',
  last_date: 'Son bakım',
  next_date: 'Sonraki bakım',
  maintenance_date: 'Bakım tarihi',
  track_type: 'Takip türü',
  serial_no: 'Seri no',
  min_stock: 'Minimum stok',
  stock_qty: 'Stok',
  unit: 'Birim',
  role: 'Rol',
  existing_person: 'Mevcut kişiye bağlandı',
  self_registered: 'Kendisi kaydoldu',
  consent: 'Fotoğraf onayı',
  status: 'Durum',
  member: 'Üye',
  facility: 'Alan',
  starts_at: 'Randevu saati',
  opens_at: 'Açılış saati',
  closes_at: 'Kapanış saati',
  reservation_id: 'Randevu',
  equipment: 'Ürün',
  requested_qty: 'İstenen adet',
  area_type: 'Alan türü',
  max_qty: 'Azami adet',
  valid_from: 'Başlangıç',
  valid_until: 'Bitiş',
  max_uses: 'Kullanım hakkı',
  used_count: 'Kullanım',
  // SUBSCRIPTION_CLOSED (P3-L3)
  grace_ends_on: 'Ek süre sonu',
  released_reservations: 'Serbest kalan randevu',
  // SUBSCRIPTION_RENEWAL_REQUESTED (P3-L3)
  new_subscription_id: 'Yeni dönem',
  starts_on: 'Başlangıç',
  ends_on: 'Bitiş',
  // Plans, prices and payments (#175)
  subscription_type: 'Abonelik türü',
  duration_kind: 'Süre',
  package_hours: 'Paket saati',
  price: 'Fiyat',
  list_price: 'Liste fiyatı',
  discount_percent: 'İndirim (%)',
  custom_price: 'Özel fiyat',
  price_reason: 'Gerekçe',
  renewal_discount_percent: 'Yenileme indirimi (%)',
  renewal_price: 'Yenileme fiyatı',
  availability_kind: 'Sunulma süresi',
  available_from: 'Sunulma başlangıcı',
  available_until: 'Sunulma bitişi',
  changes: 'Değişiklik',
  order: 'Sıra',
  payment_id: 'Ödeme',
  amount: 'Tutar',
  method: 'Yöntem',
  remaining: 'Kalan',
  payment_status: 'Ödeme durumu',
  note_id: 'Not no',
  // Safe delete and KVKK (#178)
  record: 'Silinen kayıt',
  anonymized_audit_rows: 'Anonimleştirilen günlük satırı',
  controller_name: 'Kurum adı',
  controller_address: 'Adres',
  controller_email: 'E-posta',
}

const MONEY_KEYS = new Set([
  'price',
  'list_price',
  'custom_price',
  'renewal_price',
  'amount',
  'remaining',
])

const REASON_LABELS: Record<string, string> = {
  UNKNOWN_EMAIL: 'Kayıtlı olmayan e-posta',
  WRONG_PASSWORD: 'Hatalı parola',
  ACCOUNT_LOCKED: 'Hesap kilitli',
  ACCOUNT_INACTIVE: 'Hesap pasif',
}

const DIRECTION_LABELS: Record<string, string> = {
  ARTI: 'Artış',
  EKSI: 'Azalış',
  GIRIS: 'Giriş',
  CIKIS: 'Çıkış',
}
const SOURCE_LABELS: Record<string, string> = {
  DEPO: 'Depo',
  SAHA: 'Saha',
  // Who or what booked (P3-H1)
  member: 'Üye',
  staff: 'Personel',
  fixed_slots: 'Sabit saat aboneliği',
}

/** Enum values per key; the label map is tried first, the raw text is the fallback. */
const VALUE_LABELS: Record<string, Record<string, string>> = {
  movement_type: movementTypeLabel,
  direction: DIRECTION_LABELS,
  reason: REASON_LABELS,
  person_type: personTypeLabel,
  return_condition: returnConditionLabel,
  severity: faultSeverityLabel,
  maintenance_type: maintenanceTypeLabel,
  track_type: trackTypeLabel,
  role: roleLabel,
  source: SOURCE_LABELS,
  area_type: areaTypeLabel,
  subscription_type: subscriptionTypeLabel,
  payment_status: paymentStatusLabel,
  method: paymentMethodLabel,
  duration_kind: { AYLIK: 'Aylık', SECILEN_TARIH: 'Tarih seçerek' },
  availability_kind: { SURESIZ: 'Süresiz', BIR_AY: '1 ay', TARIH_ARALIGI: 'Tarih aralığı' },
}

/**
 * SUBSCRIPTION_CREATED (P3-L1): the backend writes every subscription field, so a Paket row
 * carries an empty weekday and a Sınırsız row an empty package. Only these keys, and only for
 * this action, get Turkish labels, and their empty values are left out (0 is kept).
 */
const SUBSCRIPTION_KEY_LABELS: Record<string, string> = {
  member: 'Üye', // SUBSCRIPTION_RENEWAL_REQUESTED (P3-L3): the member's name
  member_user_id: 'Üye',
  subscription_type: 'Abonelik türü',
  starts_on: 'Başlangıç',
  ends_on: 'Bitiş',
  package_hours: 'Paket saati',
  facility_id: 'Alan',
  fixed_weekday: 'Gün',
  fixed_start_time: 'Saat',
  plan_id: 'Plan', // #175; elsewhere plan_id is a maintenance plan
  new_subscription_id: 'Yeni dönem', // SUBSCRIPTION_RENEWAL_REQUESTED (P3-L3)
}

const SUBSCRIPTION_KEYS = Object.keys(SUBSCRIPTION_KEY_LABELS)
function subscriptionKeyRank(key: string): number {
  const rank = SUBSCRIPTION_KEYS.indexOf(key)
  return rank === -1 ? SUBSCRIPTION_KEYS.length : rank
}

function subscriptionValue(key: string, value: unknown): string | undefined {
  if (key === 'subscription_type' && typeof value === 'string') {
    return subscriptionTypeLabel[value as keyof typeof subscriptionTypeLabel]
  }
  if (key === 'fixed_weekday' && typeof value === 'number') return WEEKDAYS[value]
  if (key === 'fixed_start_time' && typeof value === 'string') return value.slice(0, 5)
  return undefined
}

/** Labels for "old/new" by action: "Durum: Açık → Bakımda". */
const CHANGE_LABELS: Record<
  string,
  { label: string; values: Record<string, string>; key?: string }
> = {
  FACILITY_STATUS_CHANGED: { label: 'Durum', values: facilityStatusLabel },
  FAULT_STATUS_CHANGED: { label: 'Durum', values: faultStatusLabel },
  EQUIPMENT_STATUS_CHANGED: { label: 'Durum', values: equipmentStatusLabel },
  USER_ROLE_CHANGED: { label: 'Rol', values: roleLabel },
  SUBSCRIPTION_PAYMENT_MARKED: { label: 'Ödeme', values: paymentStatusLabel },
  SUBSCRIPTION_PAYMENT_CORRECTED: { label: 'Tutar', values: {}, key: 'amount' },
}

const ID_KEYS = new Set(['fault_id', 'assignment_id', 'plan_id', 'request_id', 'category_id'])
const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/
const ISO_TIMESTAMP = /^\d{4}-\d{2}-\d{2}T/

function plain(key: string, value: unknown, labels: Record<string, string>): string {
  if (value === null || value === undefined || value === '') return '—'
  if (typeof value === 'boolean') {
    if (key === 'is_active') return value ? 'Aktif' : 'Pasif'
    return value ? 'Evet' : 'Hayır'
  }
  if (MONEY_KEYS.has(key) && !Array.isArray(value) && typeof value !== 'object') {
    return formatMoney(value as string | number)
  }
  if (typeof value === 'number') {
    if (labels[key]) return labels[key]
    return ID_KEYS.has(key) || key.endsWith('_id') ? `#${value}` : formatNumber(value)
  }
  if (typeof value === 'string') {
    const mapped = VALUE_LABELS[key]?.[value]
    if (mapped) return mapped
    if (ISO_DATE.test(value)) return formatDate(value)
    if (ISO_TIMESTAMP.test(value)) return formatDateTime(value)
    return value
  }
  if (Array.isArray(value)) return value.map((item) => plain(key, item, labels)).join(', ')
  if (typeof value === 'object') {
    const object = value as Record<string, unknown>
    // An update writes {"field": {"old": x, "new": y}}.
    if ('old' in object || 'new' in object) {
      return `${plain(key, object.old, {})} → ${plain(key, object.new, {})}`
    }
    const entries = Object.entries(object)
    // The snapshot of a deleted record holds every column; show the filled ones with a name.
    const shown =
      key === 'record'
        ? entries.filter(([k, v]) => KEY_LABELS[k] && k !== 'plan_id' && v !== null)
        : entries
    return shown
      .map(
        ([inner, innerValue]) => `${KEY_LABELS[inner] ?? inner}: ${plain(inner, innerValue, {})}`,
      )
      .join(', ')
  }
  return String(value)
}

export interface DetailPart {
  key: string
  label: string
  value: string
}

/** Key/value parts of `details` with Turkish labels, in the order the backend wrote them. */
export function detailParts(log: AuditLog, names: NameBook = EMPTY_NAMES): DetailPart[] {
  const details = log.details
  if (!details) return []
  // Names for the ids in this row's details, by details key ("equipment_id" -> "Futbol Topu").
  const labels: Record<string, string> = {}
  for (const [key, book] of Object.entries(DETAIL_BOOK)) {
    const id = details[key]
    const name = typeof id === 'number' ? names[book][id] : undefined
    if (name) labels[key] = name
  }
  const parts: DetailPart[] = []
  const change = CHANGE_LABELS[log.action]
  const hasChange = 'old' in details && 'new' in details
  if (hasChange) {
    const values = change?.values ?? {}
    const show = (value: unknown) =>
      typeof value === 'string' && values[value]
        ? values[value]
        : plain(change?.key ?? '', value, {})
    parts.push({
      key: 'change',
      label: change?.label ?? 'Değişiklik',
      value: `${show(details.old)} → ${show(details.new)}`,
    })
  }
  // P3-L1 and the renewal request of P3-L3: subscription labels, form order, no empty fields.
  const subscription =
    log.action === 'SUBSCRIPTION_CREATED' || log.action === 'SUBSCRIPTION_RENEWAL_REQUESTED'
  const entries = Object.entries(details)
  // MySQL stores JSON keys sorted; a subscription reads better in the order of its form.
  if (subscription) entries.sort(([a], [b]) => subscriptionKeyRank(a) - subscriptionKeyRank(b))
  for (const [key, value] of entries) {
    if (hasChange && (key === 'old' || key === 'new')) continue
    if (subscription) {
      if (value === null || value === undefined || value === '') continue
      const label = SUBSCRIPTION_KEY_LABELS[key] ?? KEY_LABELS[key] ?? key
      const shown = subscriptionValue(key, value) ?? plain(key, value, labels)
      parts.push({ key, label, value: shown })
      continue
    }
    // Elsewhere request_id is a scrap request.
    const label =
      log.action === 'USER_ANONYMIZED' && key === 'request_id' ? 'KVKK talebi' : KEY_LABELS[key]
    parts.push({ key, label: label ?? key, value: plain(key, value, labels) })
  }
  return parts
}
