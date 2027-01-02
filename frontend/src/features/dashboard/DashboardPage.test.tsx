import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { apiError, mockApi } from '../../test/api-mock'
import type { DashboardSummary } from './api'
import { timeAgo } from './relative-time'

const ME = {
  user_id: 1,
  full_name: 'Ayşe Yılmaz',
  email: 'yonetici@stets.local',
  role: { role_id: 1, role_name: 'YONETICI' },
}

const FULL: DashboardSummary = {
  total_products: 5000,
  total_quantity: 61250,
  low_stock_products: 3,
  active_assignments: 42,
  overdue_assignments: 2,
  open_faults: 5,
  upcoming_maintenance: 2,
  overdue_maintenance: 1,
  role_counts: {},
  recent_alerts: [],
}

const PAYMENTS = {
  collected_today: '1250.00',
  collected_month: '9000.00',
  outstanding_total: '500.00',
  late_count: 2,
}

const NOTHING_READY: DashboardSummary = {
  total_products: null,
  total_quantity: null,
  low_stock_products: null,
  active_assignments: null,
  overdue_assignments: null,
  open_faults: null,
  upcoming_maintenance: null,
  overdue_maintenance: null,
  role_counts: {},
  recent_alerts: [],
}

function openDashboard(summary: unknown) {
  const api = mockApi({
    'GET /api/v1/auth/me': ME,
    'GET /api/v1/dashboard/summary': summary as object,
    'GET /api/v1/subscription-payments/summary': PAYMENTS,
    'GET /api/v1/privacy/erasure-requests': { items: [], total: 0, page: 1, page_size: 20 },
  })
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', '/')
  render(<App />)
  return api
}

async function indicator(label: string) {
  const stats = await screen.findByRole('region', { name: 'Göstergeler' })
  return within(stats).getByText(label).parentElement as HTMLElement
}

describe('Genel Bakış (FR-38, K1)', () => {
  it('shows the six indicators with Turkish number format and subtitles', async () => {
    openDashboard(FULL)

    expect(await indicator('Toplam Ürün')).toHaveTextContent('5.000')
    expect(await indicator('Toplam Ürün')).toHaveTextContent('61.250 adet toplam miktar')
    expect(await indicator('Düşük Stok')).toHaveTextContent('3')
    expect(await indicator('Aktif Zimmet')).toHaveTextContent('42')
    expect(await indicator('Gecikmiş İade')).toHaveTextContent('2')
    expect(await indicator('Açık Arıza')).toHaveTextContent('5')
    expect(await indicator('Yaklaşan Bakım')).toHaveTextContent('3 gün içinde · 1 gecikmiş')
    expect(screen.getByText(/Son güncelleme:/)).toBeInTheDocument()
  })

  it('zero is shown as 0, not as "not ready"', async () => {
    openDashboard({
      ...FULL,
      total_products: 0,
      total_quantity: 0,
      upcoming_maintenance: 0,
      overdue_maintenance: 0,
    })

    expect(await indicator('Toplam Ürün')).toHaveTextContent('0 adet toplam miktar')
    expect(await indicator('Yaklaşan Bakım')).toHaveTextContent(/^.*0.*3 gün içinde$/)
    expect(screen.queryByText('Veri hazırlanıyor')).not.toBeInTheDocument()
  })

  it('a module that is not ready shows "—" and "Veri hazırlanıyor", never a number', async () => {
    openDashboard({ ...NOTHING_READY, active_assignments: 7, overdue_assignments: 1 })

    expect(await indicator('Aktif Zimmet')).toHaveTextContent('7')
    const products = await indicator('Toplam Ürün')
    expect(products).toHaveTextContent('—')
    expect(products).toHaveTextContent('Veri hazırlanıyor')
    expect(within(products).getByLabelText('Veri hazırlanıyor')).toBeInTheDocument()
    expect(screen.getAllByText('Veri hazırlanıyor')).toHaveLength(4)
  })

  it('shows a Proje 3 count only when the server sends it for the role (P3-K5)', async () => {
    openDashboard({ ...FULL, role_counts: { pending_equipment_requests: 6 } })

    expect(await indicator('Bekleyen Ekipman Talepleri')).toHaveTextContent('6')
    for (const label of [
      'Bugünkü Randevular',
      'Şu An İçeride',
      'Ödeme Bekleyen Abonelikler',
      'Ertelenen Randevular',
    ]) {
      expect(screen.queryByText(label)).not.toBeInTheDocument()
    }
  })

  it('shows the counts of the reception; one that is not ready has no number', async () => {
    openDashboard({
      ...FULL,
      role_counts: {
        todays_reservations: 9,
        inside_now: 0,
        payment_pending: 3,
        postponed_reservations: null,
      },
    })

    expect(await indicator('Bugünkü Randevular')).toHaveTextContent('9')
    expect(await indicator('Şu An İçeride')).toHaveTextContent('0')
    expect(await indicator('Ödeme Bekleyen Abonelikler')).toHaveTextContent('3ek süredekiler dahil')
    expect(await indicator('Ertelenen Randevular')).toHaveTextContent('Veri hazırlanıyor')
    expect(await indicator('Toplam Ürün')).toHaveTextContent('5.000') // the first six stay
  })

  it('lists the open alerts with their type, message and age', async () => {
    const recent = new Date(Date.now() - 2 * 60 * 60 * 1000).toISOString()
    openDashboard({
      ...FULL,
      recent_alerts: [
        {
          alert_id: 9,
          alert_type: 'DUSUK_STOK',
          message: 'Futbol Topu stok seviyesi kritik (8/10).',
          entity_type: 'equipment',
          entity_id: 12,
          is_read: true,
          created_at: recent,
        },
        {
          alert_id: 8,
          alert_type: 'IADE_GECIKTI',
          message: 'Basketbol Topu, 3 gün gecikti.',
          entity_type: 'assignment',
          entity_id: 4,
          is_read: false,
          created_at: recent,
        },
      ],
    })

    const card = (await screen.findByRole('heading', { name: 'Son Bildirimler' })).closest(
      'section',
    )!
    const items = within(card).getAllByRole('listitem')
    expect(items).toHaveLength(2)
    expect(items[0]).toHaveTextContent('Düşük Stok')
    expect(items[0]).toHaveTextContent('Futbol Topu stok seviyesi kritik (8/10).')
    expect(items[0]).toHaveTextContent('2 saat önce')
    expect(items[1]).toHaveTextContent('İade Gecikti')
  })

  it('no open alerts: a short empty message', async () => {
    openDashboard(FULL)

    expect(await screen.findByText('Açık bildirim yok')).toBeInTheDocument()
  })

  it('a failed load shows the error state and "Tekrar Dene" loads again', async () => {
    let fail = true
    mockApi({
      'GET /api/v1/auth/me': ME,
      'GET /api/v1/dashboard/summary': () =>
        fail ? apiError(500, 'INTERNAL_ERROR', 'Beklenmeyen bir hata oluştu.') : FULL,
    })
    window.localStorage.setItem('stets.v1.hadSession', '1')
    window.history.replaceState(null, '', '/')
    render(<App />)

    expect(await screen.findByText('Göstergeler yüklenemedi')).toBeInTheDocument()
    fail = false
    await userEvent.click(screen.getByRole('button', { name: 'Tekrar Dene' }))

    expect(await indicator('Toplam Ürün')).toHaveTextContent('5.000')
  })
})

describe('timeAgo', () => {
  const now = Date.parse('2026-12-10T12:00:00Z')
  const ago = (ms: number) => new Date(now - ms).toISOString()

  it.each([
    [10_000, 'az önce'],
    [5 * 60_000, '5 dakika önce'],
    [2 * 3_600_000, '2 saat önce'],
    [26 * 3_600_000, 'dün'],
    [3 * 86_400_000, '3 gün önce'],
  ])('%i ms ago → %s', (ms, text) => {
    expect(timeAgo(ago(ms), now)).toBe(text)
  })

  it('older than a week shows the Istanbul date and time', () => {
    expect(timeAgo('2026-12-01T09:15:00Z', now)).toBe('01.12.2026 12:15')
  })
})
