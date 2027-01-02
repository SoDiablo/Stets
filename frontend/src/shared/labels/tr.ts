/**
 * Turkish UI labels for every enum code — the only place they are written
 * (database-schema.md §4, design reference §5). Owner: Kusai; ask before changing.
 *
 *   <Badge tone={equipmentStatusTone[item.status]}>{equipmentStatusLabel[item.status]}</Badge>
 */
import type { Tone } from '../ui/tone'

export type RoleName = 'YONETICI' | 'DEPO_SORUMLUSU' | 'TEKNIK_PERSONEL' | 'UYE'
export const roleLabel: Record<RoleName, string> = {
  YONETICI: 'Yönetici',
  DEPO_SORUMLUSU: 'Depo Sorumlusu',
  TEKNIK_PERSONEL: 'Teknik Personel',
  UYE: 'Üye',
}

export type PersonType = 'PERSONEL' | 'SPORCU' | 'UYE'
export const personTypeLabel: Record<PersonType, string> = {
  PERSONEL: 'Personel',
  SPORCU: 'Sporcu',
  UYE: 'Üye',
}

export type FacilityStatus = 'ACIK' | 'BAKIMDA' | 'ARIZALI' | 'KAPALI'
export const facilityStatusLabel: Record<FacilityStatus, string> = {
  ACIK: 'Kullanıma Açık',
  BAKIMDA: 'Bakımda',
  ARIZALI: 'Arızalı',
  KAPALI: 'Kullanıma Kapalı',
}
export const facilityStatusTone: Record<FacilityStatus, Tone> = {
  ACIK: 'success',
  BAKIMDA: 'info',
  ARIZALI: 'danger',
  KAPALI: 'neutral',
}

export type TrackType = 'SAYIMLI' | 'SERINO'
export const trackTypeLabel: Record<TrackType, string> = {
  SAYIMLI: 'Sayımlı',
  SERINO: 'Seri Numaralı',
}

export type EquipmentStatus = 'AKTIF' | 'PASIF' | 'HURDA'
export const equipmentStatusLabel: Record<EquipmentStatus, string> = {
  AKTIF: 'Aktif',
  PASIF: 'Pasif',
  HURDA: 'Hurda',
}
export const equipmentStatusTone: Record<EquipmentStatus, Tone> = {
  AKTIF: 'success',
  PASIF: 'neutral',
  HURDA: 'danger',
}

export type MovementType =
  'GIRIS' | 'CIKIS' | 'ZIMMET' | 'IADE' | 'DUZELTME' | 'HURDA' | 'ARIZA' | 'ONARIM'
export const movementTypeLabel: Record<MovementType, string> = {
  GIRIS: 'Giriş',
  CIKIS: 'Çıkış',
  ZIMMET: 'Zimmet',
  IADE: 'İade',
  DUZELTME: 'Düzeltme',
  HURDA: 'Hurda',
  ARIZA: 'Arızaya Ayrıldı',
  ONARIM: 'Onarımdan Döndü',
}

export type AssignmentStatus = 'ACIK' | 'GECIKMIS' | 'KAPANDI'
export const assignmentStatusLabel: Record<AssignmentStatus, string> = {
  ACIK: 'Aktif',
  GECIKMIS: 'Gecikmiş',
  KAPANDI: 'Kapandı',
}
export const assignmentStatusTone: Record<AssignmentStatus, Tone> = {
  ACIK: 'success',
  GECIKMIS: 'danger',
  KAPANDI: 'neutral',
}

export type ReturnCondition = 'SAGLAM' | 'HASARLI' | 'KAYIP'
export const returnConditionLabel: Record<ReturnCondition, string> = {
  SAGLAM: 'Sağlam',
  HASARLI: 'Hasarlı',
  KAYIP: 'Kayıp',
}
export const returnConditionTone: Record<ReturnCondition, Tone> = {
  SAGLAM: 'success',
  HASARLI: 'warning',
  KAYIP: 'danger',
}

export type MaintenanceType =
  | 'BICME'
  | 'HAVALANDIRMA'
  | 'GUBRELEME'
  | 'SULAMA'
  | 'CIM_EKIMI'
  | 'ILACLAMA'
  // P3-Hi2 (#131)
  | 'ZEMIN_TEMIZLIGI'
  | 'CIZGI_ZEMIN_BOYAMA'
  | 'FILE_KONTROLU'
  | 'POTA_KONTROLU'
  | 'SU_ANALIZI'
  | 'FILTRE_TEMIZLIGI'
  | 'HIJYEN_DEZENFEKSIYON'
  | 'CIHAZ_BAKIMI'
  | 'TESISAT_KONTROLU'
export const maintenanceTypeLabel: Record<MaintenanceType, string> = {
  BICME: 'Biçme',
  HAVALANDIRMA: 'Havalandırma',
  GUBRELEME: 'Gübreleme',
  SULAMA: 'Sulama',
  CIM_EKIMI: 'Çim Ekimi',
  ILACLAMA: 'İlaçlama',
  ZEMIN_TEMIZLIGI: 'Zemin Temizliği',
  CIZGI_ZEMIN_BOYAMA: 'Çizgi / Zemin Boyama',
  FILE_KONTROLU: 'File Kontrolü',
  POTA_KONTROLU: 'Pota Kontrolü',
  SU_ANALIZI: 'Su Analizi (Klor / pH)',
  FILTRE_TEMIZLIGI: 'Filtre Temizliği',
  HIJYEN_DEZENFEKSIYON: 'Hijyen / Dezenfeksiyon',
  CIHAZ_BAKIMI: 'Cihaz Bakımı',
  TESISAT_KONTROLU: 'Tesisat Kontrolü',
}

export type FaultSeverity = 'DUSUK' | 'ORTA' | 'YUKSEK'
export const faultSeverityLabel: Record<FaultSeverity, string> = {
  DUSUK: 'Düşük',
  ORTA: 'Orta',
  YUKSEK: 'Yüksek',
}
export const faultSeverityTone: Record<FaultSeverity, Tone> = {
  DUSUK: 'neutral',
  ORTA: 'warning',
  YUKSEK: 'danger',
}

export type FaultStatus = 'ACIK' | 'INCELEMEDE' | 'ONARIMDA' | 'COZULDU' | 'HURDA'
export const faultStatusLabel: Record<FaultStatus, string> = {
  ACIK: 'Açık',
  INCELEMEDE: 'İncelemede',
  ONARIMDA: 'Onarımda',
  COZULDU: 'Çözüldü',
  HURDA: 'Hurda',
}
export const faultStatusTone: Record<FaultStatus, Tone> = {
  ACIK: 'danger',
  INCELEMEDE: 'warning',
  ONARIMDA: 'info',
  COZULDU: 'success',
  HURDA: 'neutral',
}
/** Extra chip while a scrap request waits for the Yönetici (design reference §5). */
export const scrapPendingLabel = 'Hurda Onayı Bekliyor'
export const scrapPendingTone: Tone = 'warning'

export type AlertType = 'DUSUK_STOK' | 'BAKIM_YAKLASIYOR' | 'BAKIM_GECIKTI' | 'IADE_GECIKTI'
export const alertTypeLabel: Record<AlertType, string> = {
  DUSUK_STOK: 'Düşük Stok',
  BAKIM_YAKLASIYOR: 'Bakım Yaklaşıyor',
  BAKIM_GECIKTI: 'Bakım Gecikti',
  IADE_GECIKTI: 'İade Gecikti',
}
export const alertTypeTone: Record<AlertType, Tone> = {
  DUSUK_STOK: 'warning',
  BAKIM_YAKLASIYOR: 'warning',
  BAKIM_GECIKTI: 'danger',
  IADE_GECIKTI: 'danger',
}

export type AlertStatus = 'ACIK' | 'OKUNDU' | 'COZULDU'
export const alertStatusLabel: Record<AlertStatus, string> = {
  ACIK: 'Açık',
  OKUNDU: 'Okundu',
  COZULDU: 'Çözüldü',
}

/** Derived from stock_qty and min_stock (D-17). */
export type StockState = 'YETERLI' | 'DUSUK' | 'TUKENDI'
export const stockStateLabel: Record<StockState, string> = {
  YETERLI: 'Yeterli',
  DUSUK: 'Düşük Stok',
  TUKENDI: 'Tükendi',
}
export const stockStateTone: Record<StockState, Tone> = {
  YETERLI: 'success',
  DUSUK: 'warning',
  TUKENDI: 'danger',
}

/** Derived due state of a maintenance plan (team proposal, D-24). */
export type PlanDueState = 'PLANLANDI' | 'BAKIM_YAKLASIYOR' | 'BAKIM_GECIKTI'
export const planDueStateLabel: Record<PlanDueState, string> = {
  PLANLANDI: 'Planlandı',
  BAKIM_YAKLASIYOR: 'Bakım Yaklaşıyor',
  BAKIM_GECIKTI: 'Bakım Gecikti',
}
export const planDueStateTone: Record<PlanDueState, Tone> = {
  PLANLANDI: 'success',
  BAKIM_YAKLASIYOR: 'warning',
  BAKIM_GECIKTI: 'danger',
}

export const userActiveLabel = { true: 'Aktif', false: 'Pasif' } as const
export const userActiveTone: Record<'true' | 'false', Tone> = { true: 'success', false: 'neutral' }

export type ReservationStatus = 'AKTIF' | 'IPTAL' | 'ERTELENDI' | 'TAMAMLANDI' | 'GELMEDI'
export const reservationStatusLabel: Record<ReservationStatus, string> = {
  AKTIF: 'Aktif',
  IPTAL: 'İptal',
  ERTELENDI: 'Ertelendi',
  TAMAMLANDI: 'Tamamlandı',
  GELMEDI: 'Gelmedi',
}
export const reservationStatusTone: Record<ReservationStatus, Tone> = {
  AKTIF: 'success',
  IPTAL: 'neutral',
  ERTELENDI: 'warning',
  TAMAMLANDI: 'info',
  GELMEDI: 'danger',
}

export type EquipmentRequestStatus = 'BEKLIYOR' | 'ATANDI' | 'REDDEDILDI' | 'IPTAL'
export const equipmentRequestStatusLabel: Record<EquipmentRequestStatus, string> = {
  BEKLIYOR: 'Bekliyor',
  ATANDI: 'Atandı',
  REDDEDILDI: 'Reddedildi',
  IPTAL: 'İptal',
}

export type SubscriptionType = 'SINIRSIZ' | 'PAKET' | 'SABIT_SAAT'
export const subscriptionTypeLabel: Record<SubscriptionType, string> = {
  SINIRSIZ: 'Sınırsız Aylık',
  PAKET: 'Paket',
  SABIT_SAAT: 'Sabit Saat',
}

/** Where a subscription stands today (Abonelikler report, P3-L5). */
export type SubscriptionState = 'AKTIF' | 'EK_SURE' | 'KAPANDI'
export const subscriptionStateLabel: Record<SubscriptionState, string> = {
  AKTIF: 'Aktif',
  EK_SURE: 'Ek sürede',
  KAPANDI: 'Kapandı',
}
export const subscriptionStateTone: Record<SubscriptionState, Tone> = {
  AKTIF: 'success',
  EK_SURE: 'warning',
  KAPANDI: 'neutral',
}

export type PaymentStatus = 'ODEME_BEKLENIYOR' | 'ODENDI'
export const paymentStatusLabel: Record<PaymentStatus, string> = {
  ODEME_BEKLENIYOR: 'Ödeme bekleniyor',
  ODENDI: 'Ödendi',
}
/** Where the payment of a subscription stands today (#175): from its price, payments and dates. */
export type PaymentState = 'ODENDI' | 'KISMI' | 'ODEME_BEKLENIYOR' | 'GECIKTI'
export const paymentStateLabel: Record<PaymentState, string> = {
  ODENDI: 'Ödendi',
  KISMI: 'Kısmi ödendi',
  ODEME_BEKLENIYOR: 'Ödeme bekleniyor',
  GECIKTI: 'Gecikti',
}
export const paymentStateTone: Record<PaymentState, Tone> = {
  ODENDI: 'success',
  KISMI: 'info',
  ODEME_BEKLENIYOR: 'warning',
  GECIKTI: 'danger',
}
export type PaymentMethod = 'NAKIT' | 'KART' | 'HAVALE'
export const paymentMethodLabel: Record<PaymentMethod, string> = {
  NAKIT: 'Nakit',
  KART: 'Kart',
  HAVALE: 'Havale',
}

export const paymentStatusTone: Record<PaymentStatus, Tone> = {
  ODEME_BEKLENIYOR: 'warning',
  ODENDI: 'success',
}
