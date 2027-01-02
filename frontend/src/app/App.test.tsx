import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { api } from '../shared/api/client'
import type { RoleName } from '../shared/labels/tr'
import { apiError, mockApi } from '../test/api-mock'
import { App } from './App'
import { MAIN_NAV, SETTINGS_NAV } from './navigation'

const ROLE_IDS: Record<RoleName, number> = {
  YONETICI: 1,
  DEPO_SORUMLUSU: 2,
  TEKNIK_PERSONEL: 3,
  UYE: 4,
}
const NAMES: Record<RoleName, string> = {
  YONETICI: 'Ayşe Yılmaz',
  DEPO_SORUMLUSU: 'Ahmet Demir',
  TEKNIK_PERSONEL: 'Zeynep Arslan',
  UYE: 'Elif Şahin',
}

function sessionUser(role: RoleName) {
  return {
    user_id: ROLE_IDS[role],
    full_name: NAMES[role],
    email: `${role.toLowerCase()}@stets.local`,
    role: { role_id: ROLE_IDS[role], role_name: role },
  }
}

function loginResponse(role: RoleName) {
  return {
    ...sessionUser(role),
    is_active: true,
    locked_until: null,
    created_at: '2026-12-08T09:00:00Z',
  }
}

/** Opens the app at `path`; `as` = an existing session of that role. */
function openApp(path: string, as?: RoleName) {
  if (as) window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', path)
  return render(<App />)
}

async function fillLogin(email: string, password: string) {
  await userEvent.type(screen.getByLabelText('E-posta adresi'), email)
  await userEvent.type(screen.getByLabelText('Parola'), password)
}

function sidebarItems() {
  const nav = screen.getByRole('navigation', { name: 'Sayfalar' })
  return within(nav)
    .getAllByRole('link')
    .map((link) => link.textContent)
}

describe('session start', () => {
  it('a first visit goes to the login page without asking the server', async () => {
    const mock = mockApi({})

    openApp('/stok')

    expect(
      await screen.findByRole('heading', { name: 'Hesabınıza giriş yapın' }),
    ).toBeInTheDocument()
    expect(mock.calls).toEqual([])
    expect(mock.unhandled).toEqual([])
  })

  it('an existing session opens the shell with the user and role', async () => {
    mockApi({ 'GET /api/v1/auth/me': sessionUser('YONETICI') })

    openApp('/', 'YONETICI')

    expect(await screen.findByRole('heading', { name: 'Genel Bakış' })).toBeInTheDocument()
    expect(screen.getByText('Ayşe Yılmaz')).toBeInTheDocument()
    expect(screen.getByText('Yönetici')).toBeInTheDocument()
  })

  it('a session that ran out shows "Oturumunuz sona erdi" and returns to the page after login', async () => {
    mockApi({
      'GET /api/v1/auth/me': apiError(
        401,
        'UNAUTHENTICATED',
        'Oturumunuz sona erdi. Lütfen tekrar giriş yapın.',
      ),
      'POST /api/v1/auth/login': loginResponse('DEPO_SORUMLUSU'),
    })

    openApp('/zimmet', 'DEPO_SORUMLUSU')

    expect(await screen.findByText('Oturumunuz sona erdi')).toBeInTheDocument()
    await fillLogin('depo_sorumlusu@stets.local', 'local-demo-2026')
    await userEvent.click(screen.getByRole('button', { name: 'Giriş Yap' }))
    expect(await screen.findByRole('heading', { name: 'Zimmet / İade' })).toBeInTheDocument()
  })

  it('any 401 during work ends the session (NFR-05, BR-16)', async () => {
    mockApi({
      'GET /api/v1/auth/me': sessionUser('YONETICI'),
      'GET /api/v1/alerts': apiError(
        401,
        'UNAUTHENTICATED',
        'Oturumunuz sona erdi. Lütfen tekrar giriş yapın.',
      ),
    })
    openApp('/', 'YONETICI')
    await screen.findByRole('heading', { name: 'Genel Bakış' })

    await act(() => api.get('/alerts').catch(() => {}))

    expect(
      await screen.findByRole('heading', { name: 'Hesabınıza giriş yapın' }),
    ).toBeInTheDocument()
    expect(screen.getByText('Oturumunuz sona erdi')).toBeInTheDocument()
  })
})

describe('sidebar and route guards (FR-03, system-architecture §5)', () => {
  it.each<[RoleName, string[]]>([
    [
      'YONETICI',
      [
        'Dashboard',
        'Stok Yönetimi',
        'Zimmet / İade',
        'Saha Yönetimi',
        'Bakım & Onarım',
        'Arıza Takibi',
        'Raporlar',
        'Randevular',
        'Ekipman Talepleri',
        'Üyeler',
        'Abonelikler',
        'Abonelik Planları',
        'Ödemeler',
        'QR Kapıları',
        'Kullanıcı Yönetimi',
        'Denetim Kayıtları',
        'KVKK Talepleri',
        'Ayarlar',
      ],
    ],
    [
      'DEPO_SORUMLUSU',
      [
        'Dashboard',
        'Stok Yönetimi',
        'Zimmet / İade',
        'Saha Yönetimi',
        'Arıza Takibi',
        'Raporlar',
        'Ekipman Talepleri',
        'Ayarlar',
      ],
    ],
    [
      'TEKNIK_PERSONEL',
      [
        'Dashboard',
        'Stok Yönetimi',
        'Saha Yönetimi',
        'Bakım & Onarım',
        'Arıza Takibi',
        'Raporlar',
        'Randevular',
        'Üyeler',
        'Abonelikler',
        'Abonelik Planları',
        'Ödemeler',
        'QR Kapıları',
        'Ayarlar',
      ],
    ],
  ])('%s sees exactly its menu items', async (role, items) => {
    mockApi({ 'GET /api/v1/auth/me': sessionUser(role) })

    openApp('/', role)
    await screen.findByRole('heading', { name: 'Genel Bakış' })

    expect(sidebarItems()).toEqual(items)
  })

  it('a member starts at Randevularım and sees only the member menu (P3-K1)', async () => {
    const mock = mockApi({
      'GET /api/v1/auth/me': sessionUser('UYE'),
      'GET /api/v1/me/reservations': { upcoming: [], past: [] },
      'GET /api/v1/access/my-history': [],
    })

    openApp('/', 'UYE')

    expect(await screen.findByRole('heading', { name: 'Randevularım' })).toBeInTheDocument()
    expect(sidebarItems()).toEqual([
      'Randevularım',
      'Aboneliğim',
      'QR Okut',
      'QR Oluştur',
      'Bildirimlerim',
      'Verilerim',
      'Ayarlar',
    ])
    expect(screen.queryByRole('search')).not.toBeInTheDocument()
    expect(mock.unhandled).toEqual([]) // no staff endpoint is called
  })

  it.each([
    '/stok',
    '/zimmet',
    '/sahalar',
    '/arizalar',
    '/raporlar',
    '/kullanicilar',
    '/uyeler',
    '/abonelikler',
    '/kapilar',
  ])('a member may not open %s', async (path) => {
    mockApi({ 'GET /api/v1/auth/me': sessionUser('UYE') })

    openApp(path, 'UYE')

    expect(
      await screen.findByRole('heading', { name: 'Bu sayfaya erişim yetkiniz yok' }),
    ).toBeInTheDocument()
  })

  it('a page the role may not open says so and offers the dashboard', async () => {
    mockApi({ 'GET /api/v1/auth/me': sessionUser('TEKNIK_PERSONEL') })

    openApp('/kullanicilar', 'TEKNIK_PERSONEL')

    expect(
      await screen.findByRole('heading', { name: 'Bu sayfaya erişim yetkiniz yok' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: "Dashboard'a Dön" })).toHaveAttribute('href', '/')
  })

  it('marks the current page in the sidebar', async () => {
    mockApi({ 'GET /api/v1/auth/me': sessionUser('DEPO_SORUMLUSU') })

    openApp('/stok', 'DEPO_SORUMLUSU')
    await screen.findByRole('heading', { name: 'Ürün / Stok Listesi' })

    expect(screen.getByRole('link', { name: 'Stok Yönetimi' })).toHaveAttribute(
      'aria-current',
      'page',
    )
    expect(screen.getByRole('link', { name: 'Dashboard' })).not.toHaveAttribute('aria-current')
  })

  it('an unknown address shows "Sayfa bulunamadı" inside the shell', async () => {
    mockApi({ 'GET /api/v1/auth/me': sessionUser('YONETICI') })

    openApp('/yok-boyle-sayfa', 'YONETICI')

    expect(await screen.findByRole('heading', { name: 'Sayfa bulunamadı' })).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'Sayfalar' })).toBeInTheDocument()
  })
})

describe('module pages (M1-KUS-07)', () => {
  const AREA_PAGES: [string, string][] = [
    ['/', 'Genel Bakış'],
    ['/stok', 'Ürün / Stok Listesi'],
    ['/zimmet', 'Zimmet / İade'],
    ['/sahalar', 'Saha Yönetimi'],
    ['/bakim', 'Bakım & Onarım'],
    ['/arizalar', 'Arıza Takibi'],
    ['/raporlar', 'Raporlar'],
    ['/randevular', 'Randevular'],
    ['/ekipman-talepleri', 'Ekipman Talepleri'],
    ['/uyeler', 'Üyeler'],
    ['/abonelikler', 'Abonelikler'],
    ['/abonelik-planlari', 'Abonelik Planları'],
    ['/odemeler', 'Ödemeler'],
    ['/kapilar', 'QR Kapıları'],
    ['/kullanicilar', 'Kullanıcı Yönetimi'],
    ['/denetim', 'Denetim Kayıtları'],
    ['/kvkk-talepleri', 'KVKK Talepleri'],
    ['/ayarlar', 'Ayarlar'],
  ]

  const MEMBER_PAGES: [string, string][] = [
    ['/randevularim', 'Randevularım'],
    ['/aboneligim', 'Aboneliğim'],
    ['/qr-okut', 'QR Okut'],
    ['/qr-olustur', 'QR Oluştur'],
    ['/bildirimlerim', 'Bildirimlerim'],
    ['/verilerim', 'Verilerim'],
  ]

  it.each(MEMBER_PAGES)('%s loads for a member', async (path, title) => {
    mockApi({ 'GET /api/v1/auth/me': sessionUser('UYE') })

    openApp(path, 'UYE')

    expect(await screen.findByRole('heading', { level: 1, name: title })).toBeInTheDocument()
  })

  it.each(AREA_PAGES)('%s loads its feature page', async (path, title) => {
    mockApi({ 'GET /api/v1/auth/me': sessionUser('YONETICI') })

    openApp(path, 'YONETICI')

    expect(await screen.findByRole('heading', { level: 1, name: title })).toBeInTheDocument()
  })

  it('every sidebar item leads to a mounted page', () => {
    const paths = [...AREA_PAGES, ...MEMBER_PAGES].map(([path]) => path)
    for (const item of [...MAIN_NAV, SETTINGS_NAV]) expect(paths).toContain(item.path)
  })

  it.each<[RoleName, string, boolean]>([
    ['DEPO_SORUMLUSU', '/zimmet', true],
    ['DEPO_SORUMLUSU', '/bakim', false],
    ['TEKNIK_PERSONEL', '/bakim', true],
    ['TEKNIK_PERSONEL', '/zimmet', false],
    ['TEKNIK_PERSONEL', '/randevular', true],
    ['DEPO_SORUMLUSU', '/randevular', false],
    ['DEPO_SORUMLUSU', '/ekipman-talepleri', true],
    ['TEKNIK_PERSONEL', '/ekipman-talepleri', false],
    ['TEKNIK_PERSONEL', '/uyeler', true],
    ['DEPO_SORUMLUSU', '/uyeler', false],
    ['TEKNIK_PERSONEL', '/kapilar', true],
    ['DEPO_SORUMLUSU', '/kapilar', false],
    ['TEKNIK_PERSONEL', '/odemeler', true],
    ['DEPO_SORUMLUSU', '/odemeler', false],
    ['TEKNIK_PERSONEL', '/abonelik-planlari', true],
    ['DEPO_SORUMLUSU', '/abonelik-planlari', false],
    ['DEPO_SORUMLUSU', '/kapilar/okuyucu/1/GIRIS', false],
    ['YONETICI', '/qr-olustur', false],
    ['YONETICI', '/randevularim', false],
  ])('%s opening %s: allowed=%s', async (role, path, allowed) => {
    mockApi({ 'GET /api/v1/auth/me': sessionUser(role) })

    openApp(path, role)

    const forbidden = 'Bu sayfaya erişim yetkiniz yok'
    if (allowed) {
      expect(await screen.findByRole('heading', { level: 1 })).toBeInTheDocument()
      expect(screen.queryByText(forbidden)).not.toBeInTheDocument()
    } else {
      expect(await screen.findByRole('heading', { name: forbidden })).toBeInTheDocument()
    }
  })
})

describe('logout', () => {
  it('returns to the login page; the next login starts at the dashboard', async () => {
    const mock = mockApi({
      'GET /api/v1/auth/me': sessionUser('YONETICI'),
      'POST /api/v1/auth/logout': () => new Response(null, { status: 204 }),
      'POST /api/v1/auth/login': loginResponse('DEPO_SORUMLUSU'),
    })
    openApp('/kullanicilar', 'YONETICI')
    await screen.findByRole('heading', { name: 'Kullanıcı Yönetimi' })

    await userEvent.click(screen.getByRole('button', { name: 'Çıkış yap' }))

    expect(
      await screen.findByRole('heading', { name: 'Hesabınıza giriş yapın' }),
    ).toBeInTheDocument()
    expect(screen.queryByText('Oturumunuz sona erdi')).not.toBeInTheDocument()
    expect(window.localStorage.getItem('stets.v1.hadSession')).toBeNull()
    await fillLogin('depo@stets.local', 'local-demo-2026')
    await userEvent.click(screen.getByRole('button', { name: 'Giriş Yap' }))
    expect(await screen.findByRole('heading', { name: 'Genel Bakış' })).toBeInTheDocument()
    expect(mock.calls.map((call) => `${call.method} ${call.path}`)).toEqual([
      'GET /api/v1/auth/me',
      'POST /api/v1/auth/logout',
      'POST /api/v1/auth/login',
    ])
  })
})
