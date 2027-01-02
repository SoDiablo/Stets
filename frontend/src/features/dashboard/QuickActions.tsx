/** "Hızlı İşlemler" (#192): the work each role starts most often. Opens existing pages and forms. */
import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { usePermission } from '../../shared/hooks/useAuth'
import type { RoleName } from '../../shared/labels/tr'
import type { PageKey } from '../../shared/permissions'
import { LinkButton } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import {
  BoxIcon,
  CalendarIcon,
  ChartIcon,
  ClipboardIcon,
  ClockIcon,
  LockIcon,
  PackageIcon,
  PlusIcon,
  QrIcon,
  UserCheckIcon,
  UsersIcon,
  WrenchIcon,
} from '../../shared/ui/icons'
import { privacyApi, privacyKeys } from '../privacy/api'
import styles from './DashboardPage.module.css'

interface Action {
  page: PageKey
  label: string
  to: string
  icon: ReactNode
  /** Which waiting count is written next to the label. */
  count?: 'erasure' | 'equipment'
}

const NEW_MEMBER: Action = {
  page: 'uyeler',
  label: 'Yeni Üye',
  to: '/uyeler?yeni=1',
  icon: <PlusIcon />,
}
const PAYMENT: Action = {
  page: 'odemeler',
  label: 'Ödeme Kaydet',
  to: '/odemeler?durum=ODENMEDI',
  icon: <ClipboardIcon />,
}

const ACTIONS: Record<Exclude<RoleName, 'UYE'>, readonly Action[]> = {
  YONETICI: [
    NEW_MEMBER,
    {
      page: 'abonelikler',
      label: 'Yeni Abonelik',
      to: '/abonelikler?yeni=1',
      icon: <PlusIcon />,
    },
    PAYMENT,
    {
      page: 'sahalar',
      label: 'Kapanış Ekle',
      to: '/sahalar?islem=kapanis',
      icon: <ClockIcon />,
    },
    { page: 'raporlar', label: 'Raporlar', to: '/raporlar', icon: <ChartIcon /> },
    {
      page: 'kvkkTalepleri',
      label: 'KVKK Talepleri',
      to: '/kvkk-talepleri?durum=BEKLIYOR',
      icon: <LockIcon />,
      count: 'erasure',
    },
  ],
  TEKNIK_PERSONEL: [
    {
      page: 'randevular',
      label: 'Üye Adına Randevu',
      to: '/randevular/yeni',
      icon: <CalendarIcon />,
    },
    NEW_MEMBER,
    PAYMENT,
    { page: 'uyeler', label: 'İçeridekiler', to: '/uyeler?iceride=1', icon: <UsersIcon /> },
    { page: 'arizalar', label: 'Arıza Kaydı', to: '/arizalar', icon: <WrenchIcon /> },
    { page: 'uyeler', label: "Erişim QR'ı", to: '/uyeler?islem=erisim', icon: <QrIcon /> },
  ],
  DEPO_SORUMLUSU: [
    {
      page: 'zimmet',
      label: 'Zimmet Ver',
      to: '/zimmet?sekme=zimmetler',
      icon: <UserCheckIcon />,
    },
    {
      page: 'zimmet',
      label: 'İade Al',
      to: '/zimmet?sekme=zimmetler#aktif-zimmetler',
      icon: <ClipboardIcon />,
    },
    { page: 'stok', label: 'Stok Girişi', to: '/stok?islem=giris', icon: <PackageIcon /> },
    {
      page: 'ekipmanTalepleri',
      label: 'Ekipman Talepleri',
      to: '/ekipman-talepleri',
      icon: <BoxIcon />,
      count: 'equipment',
    },
    {
      page: 'arizalar',
      label: 'Hurda Talepleri',
      to: '/arizalar#hurda-talepleri',
      icon: <WrenchIcon />,
    },
  ],
}

export function QuickActions({ equipmentRequests }: { equipmentRequests?: number | null }) {
  const { role, canOpenPage } = usePermission()
  // Not polled: this request would keep the session open.
  const erasure = useQuery({
    queryKey: privacyKeys.requestList('BEKLIYOR', 1),
    queryFn: ({ signal }) => privacyApi.requests('BEKLIYOR', 1, signal),
    enabled: canOpenPage('kvkkTalepleri'),
  })
  if (!role || role === 'UYE') return null
  const waiting = { erasure: erasure.data?.total, equipment: equipmentRequests }
  return (
    <Card title="Hızlı İşlemler">
      <nav className={styles.actions} aria-label="Hızlı işlemler">
        {ACTIONS[role].map(({ label, to, icon, count }) => (
          <LinkButton key={label} variant="secondary" to={to} icon={icon}>
            {label}
            {count && waiting[count] ? ` (${waiting[count]})` : null}
          </LinkButton>
        ))}
      </nav>
    </Card>
  )
}
