import type { ComponentType, SVGProps } from 'react'
import type { PageKey } from '../shared/permissions'
import {
  BellIcon,
  BoxIcon,
  CalendarIcon,
  ChartIcon,
  ClipboardIcon,
  FieldIcon,
  HomeIcon,
  LockIcon,
  QrIcon,
  SettingsIcon,
  UsersIcon,
  WrenchIcon,
} from '../shared/ui/icons'

export interface NavItem {
  page: PageKey
  label: string
  path: string
  icon: ComponentType<SVGProps<SVGSVGElement>>
}

/** Sidebar items exactly as the wireframes (design reference §3); "Ayarlar" sits at the bottom. */
export const MAIN_NAV: readonly NavItem[] = [
  { page: 'dashboard', label: 'Dashboard', path: '/', icon: HomeIcon },
  { page: 'stok', label: 'Stok Yönetimi', path: '/stok', icon: BoxIcon },
  { page: 'zimmet', label: 'Zimmet / İade', path: '/zimmet', icon: ClipboardIcon },
  { page: 'sahalar', label: 'Saha Yönetimi', path: '/sahalar', icon: FieldIcon },
  { page: 'bakim', label: 'Bakım & Onarım', path: '/bakim', icon: CalendarIcon },
  { page: 'arizalar', label: 'Arıza Takibi', path: '/arizalar', icon: WrenchIcon },
  { page: 'raporlar', label: 'Raporlar', path: '/raporlar', icon: ChartIcon },
  { page: 'randevular', label: 'Randevular', path: '/randevular', icon: CalendarIcon },
  {
    page: 'ekipmanTalepleri',
    label: 'Ekipman Talepleri',
    path: '/ekipman-talepleri',
    icon: BoxIcon,
  },
  { page: 'uyeler', label: 'Üyeler', path: '/uyeler', icon: UsersIcon },
  { page: 'abonelikler', label: 'Abonelikler', path: '/abonelikler', icon: ClipboardIcon },
  {
    page: 'planlar',
    label: 'Abonelik Planları',
    path: '/abonelik-planlari',
    icon: ClipboardIcon,
  },
  { page: 'odemeler', label: 'Ödemeler', path: '/odemeler', icon: ChartIcon },
  { page: 'kapilar', label: 'QR Kapıları', path: '/kapilar', icon: QrIcon },
  { page: 'kullanicilar', label: 'Kullanıcı Yönetimi', path: '/kullanicilar', icon: UsersIcon },
  { page: 'denetim', label: 'Denetim Kayıtları', path: '/denetim', icon: ClipboardIcon },
  { page: 'kvkkTalepleri', label: 'KVKK Talepleri', path: '/kvkk-talepleri', icon: LockIcon },
  // Member menu (P3-K1); the screens arrive with P3-K2.
  { page: 'randevularim', label: 'Randevularım', path: '/randevularim', icon: CalendarIcon },
  { page: 'aboneligim', label: 'Aboneliğim', path: '/aboneligim', icon: ClipboardIcon },
  { page: 'qrOkut', label: 'QR Okut', path: '/qr-okut', icon: QrIcon },
  { page: 'qrOlustur', label: 'QR Oluştur', path: '/qr-olustur', icon: QrIcon },
  { page: 'bildirimlerim', label: 'Bildirimlerim', path: '/bildirimlerim', icon: BellIcon },
  { page: 'verilerim', label: 'Verilerim', path: '/verilerim', icon: LockIcon },
]

export const SETTINGS_NAV: NavItem = {
  page: 'ayarlar',
  label: 'Ayarlar',
  path: '/ayarlar',
  icon: SettingsIcon,
}
