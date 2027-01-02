/** #192: where the dashboard leads each role, and what the opened pages ask for. */
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { MAIN_NAV } from '../../app/navigation'
import { formatMoney } from '../../shared/format'
import type { RoleName } from '../../shared/labels/tr'
import { canOpen } from '../../shared/permissions'
import { jsonResponse, mockApi, type RouteHandler } from '../../test/api-mock'
import { todayIso } from '../maintenance/record-schema'

type StaffRole = Exclude<RoleName, 'UYE'>
const RECEPTION = {
  todays_reservations: 9,
  inside_now: 4,
  payment_pending: 3,
  postponed_reservations: 1,
}
const ROLE_COUNTS: Record<StaffRole, object> = {
  YONETICI: { ...RECEPTION, pending_equipment_requests: 6 },
  TEKNIK_PERSONEL: RECEPTION,
  DEPO_SORUMLUSU: { pending_equipment_requests: 6 },
}
const NO_ROWS = { items: [], total: 0, page: 1, page_size: 20 }
const ALERT = {
  alert_id: 9,
  alert_type: 'DUSUK_STOK',
  message: 'Futbol Topu stok seviyesi kritik (8/10).',
  entity_type: 'equipment',
  entity_id: 12,
  is_read: false,
  created_at: '2027-01-02T09:00:00Z',
}

function open(role: StaffRole, path = '/', routes: Record<string, object | RouteHandler> = {}) {
  const api = mockApi({
    'GET /api/v1/auth/me': {
      user_id: 1,
      full_name: 'Ayşe Yılmaz',
      email: 'ayse@test.local',
      role: { role_id: 1, role_name: role },
    },
    'GET /api/v1/dashboard/summary': {
      total_products: 20,
      total_quantity: 300,
      low_stock_products: 3,
      active_assignments: 42,
      overdue_assignments: 2,
      open_faults: 5,
      upcoming_maintenance: 2,
      overdue_maintenance: 1,
      role_counts: ROLE_COUNTS[role],
      recent_alerts: [ALERT, { ...ALERT, alert_id: 8, entity_type: 'assignment' }],
    },
    'GET /api/v1/subscription-payments/summary': {
      collected_today: '1250.00',
      collected_month: '9000.00',
      outstanding_total: '500.00',
      late_count: 2,
    },
    'GET /api/v1/privacy/erasure-requests': { ...NO_ROWS, total: 2 },
    ...routes,
  })
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', path)
  render(<App />)
  return api
}

const linksIn = async (role: 'region' | 'navigation', name: string) =>
  within(await screen.findByRole(role, { name })).getAllByRole('link')
const names = (links: HTMLElement[]) =>
  links.map((link) => link.getAttribute('aria-label') ?? link.textContent)

const COMMON = ['Toplam Ürün: 20', 'Düşük Stok: 3']
const ASSIGNMENTS = ['Aktif Zimmet: 42', 'Gecikmiş İade: 2']
const RECEPTION_CARDS = [
  'Bugünkü Randevular: 9',
  'Şu An İçeride: 4',
  'Ödeme Bekleyen Abonelikler: 3',
  `Bugün Alınan: ${formatMoney(1250)}`,
  'Geciken Ödeme: 2',
  'Ertelenen Randevular: 1',
]
const FAULTS = 'Açık Arıza: 5'
const CARE = 'Yaklaşan Bakım: 2'
const REQUESTS = 'Bekleyen Ekipman Talepleri: 6'

describe('Dashboard links (#192)', () => {
  it.each<[StaffRole, string[], string[]]>([
    [
      'YONETICI',
      [...COMMON, ...ASSIGNMENTS, FAULTS, CARE, ...RECEPTION_CARDS, REQUESTS],
      [
        'Yeni Üye',
        'Yeni Abonelik',
        'Ödeme Kaydet',
        'Kapanış Ekle',
        'Raporlar',
        'KVKK Talepleri (2)',
      ],
    ],
    [
      'TEKNIK_PERSONEL',
      [...COMMON, FAULTS, CARE, ...RECEPTION_CARDS],
      [
        'Üye Adına Randevu',
        'Yeni Üye',
        'Ödeme Kaydet',
        'İçeridekiler',
        'Arıza Kaydı',
        "Erişim QR'ı",
      ],
    ],
    [
      'DEPO_SORUMLUSU',
      [...COMMON, ...ASSIGNMENTS, FAULTS, REQUESTS],
      ['Zimmet Ver', 'İade Al', 'Stok Girişi', 'Ekipman Talepleri (6)', 'Hurda Talepleri'],
    ],
  ])('%s: its own cards and actions, none to a forbidden page', async (role, cards, actions) => {
    const api = open(role)
    const cardLinks = await linksIn('region', 'Göstergeler')
    await waitFor(() => expect(names(cardLinks)).toEqual(cards))
    const actionLinks = await linksIn('navigation', 'Hızlı işlemler')
    await waitFor(() => expect(names(actionLinks)).toEqual(actions))

    for (const link of [...cardLinks, ...actionLinks]) {
      const path = new URL((link as HTMLAnchorElement).href).pathname
      const page = MAIN_NAV.find((item) => item.path === `/${path.split('/')[1]}`)?.page
      expect(page && canOpen(page, role), path).toBe(true)
    }
    // Nothing is asked from an endpoint the role may not use.
    const asked = api.calls.map((call) => call.path)
    expect(asked.includes('/api/v1/privacy/erasure-requests')).toBe(role === 'YONETICI')
    expect(asked.includes('/api/v1/subscription-payments/summary')).toBe(role !== 'DEPO_SORUMLUSU')
  })

  it('a recent notification opens its record and becomes read', async () => {
    const api = open('TEKNIK_PERSONEL', '/', {
      'PATCH /api/v1/alerts/:id/read': () => jsonResponse(null, 204),
    })
    const card = (await screen.findByRole('heading', { name: 'Son Bildirimler' })).closest(
      'section',
    )!
    // Teknik Personel cannot open Zimmet: that alert is plain text.
    const buttons = within(card).getAllByRole('button')
    expect(buttons).toHaveLength(1)

    await userEvent.click(buttons[0])

    await waitFor(() => expect(window.location.pathname).toBe('/stok/urunler/12'))
    expect(api.calls.some((call) => call.path === '/api/v1/alerts/9/read')).toBe(true)
  })
})

describe('Filters from the URL (#192)', () => {
  it.each<[string, string, Record<string, string>]>([
    ['/stok?durum=AZALAN', 'equipment', { low_stock: 'true', status: 'AKTIF' }],
    ['/zimmet?sekme=zimmetler', 'assignments', { open_only: 'true', overdue_only: 'false' }],
    ['/zimmet?sekme=zimmetler&gecikmis=1', 'assignments', { overdue_only: 'true' }],
    ['/arizalar?durum=ACIKLAR', 'faults', { open_only: 'true' }],
    ['/bakim?durum=YAKLASAN', 'maintenance-plans', { due_within_days: '3', is_active: 'true' }],
    ['/randevular?durum=GECERLI', 'reservations', { valid_only: 'true', day: todayIso() }],
    [
      '/randevular?durum=ERTELENDI&sonrasi=1',
      'reservations',
      { status: 'ERTELENDI', and_later: 'true', day: todayIso() },
    ],
    ['/odemeler?durum=GECIKTI', 'subscription-payments', { state: 'GECIKTI' }],
    ['/kvkk-talepleri?durum=BEKLIYOR', 'privacy/erasure-requests', { status: 'BEKLIYOR' }],
  ])('%s asks the server for what the card counts', async (path, endpoint, expected) => {
    const api = open('YONETICI', path, { [`GET /api/v1/${endpoint}`]: NO_ROWS })

    await waitFor(() => {
      const calls = api.calls.filter((call) => call.path === `/api/v1/${endpoint}`)
      expect(calls.map((call) => Object.fromEntries(call.query))).toContainEqual(
        expect.objectContaining(expected),
      )
    })
  })

  it('an unknown value in the URL is ignored', async () => {
    const api = open('YONETICI', '/randevular?durum=BILINMEYEN', {
      'GET /api/v1/reservations': NO_ROWS,
    })
    await screen.findByText('Randevu bulunamadı')
    const call = api.calls.find((item) => item.path === '/api/v1/reservations')
    expect(call?.query.get('status') || null).toBeNull()
  })

  it('İçeridekiler lists who is inside; the search narrows it', async () => {
    const entry = { facility_name: 'Kort 1', entered_at: '2027-01-05T15:00:00Z' }
    open('TEKNIK_PERSONEL', '/uyeler?iceride=1', {
      'GET /api/v1/members': NO_ROWS,
      'GET /api/v1/access/inside': [
        { ...entry, user_id: 9, full_name: 'Elif Şahin' },
        { ...entry, user_id: 10, full_name: 'Can Kaya' },
      ],
    })
    const table = await screen.findByRole('table', { name: 'İçerideki üyeler' })
    expect(within(table).getAllByRole('row')).toHaveLength(3)

    await userEvent.type(screen.getByRole('searchbox', { name: 'Üye ara' }), 'ELİF')
    await waitFor(() => expect(within(table).getAllByRole('row')).toHaveLength(2))

    await userEvent.click(screen.getByRole('button', { name: 'Elif Şahin: çıkış yap' }))
    expect(await screen.findByRole('dialog')).toHaveTextContent('Elif Şahin, Kort 1 alanına')
  })
})

describe('Quick actions open the existing forms (#192)', () => {
  it.each<[StaffRole, string, string]>([
    ['YONETICI', '/uyeler?yeni=1', 'Yeni Üye'],
    ['YONETICI', '/abonelikler?yeni=1', 'Yeni Abonelik'],
  ])('%s %s', async (role, path, title) => {
    open(role, path, { 'GET /api/v1/members': NO_ROWS, 'GET /api/v1/subscriptions': NO_ROWS })

    expect(
      within(await screen.findByRole('dialog')).getByRole('heading', { name: title }),
    ).toBeInTheDocument()
  })

  it('Kapanış Ekle: the chosen area opens its closure form', async () => {
    const area = {
      facility_id: 7,
      name: 'Kort 1',
      facility_type: 'Tenis Kortu',
      area_type: 'TENIS',
      status: 'ACIK',
      opens_at: '08:00:00',
      closes_at: '23:00:00',
    }
    open('YONETICI', '/sahalar?islem=kapanis', {
      'GET /api/v1/facilities': { ...NO_ROWS, items: [area], total: 1 },
      'GET /api/v1/facilities/:id': area,
      'GET /api/v1/facilities/:id/closures': NO_ROWS,
      'GET /api/v1/facility-closures': NO_ROWS,
    })
    await userEvent.click(await screen.findByRole('link', { name: 'Kort 1' }))

    expect(
      within(await screen.findByRole('dialog')).getByRole('heading', { name: 'Kapanış ekle' }),
    ).toBeInTheDocument()
  })
})
