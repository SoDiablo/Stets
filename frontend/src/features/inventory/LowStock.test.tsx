import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { mockApi, type ApiCall, type RouteHandler } from '../../test/api-mock'
import type { Equipment } from './api'

/**
 * [L5] #13 - "Düşük Stok" badge and filter (FR-12, FR-14). The backend raises / resolves the
 * DUSUK_STOK alert; the screens must show the state and refresh right after the actions that
 * change it (stock movement, minimum edit).
 */

type Role = 'YONETICI' | 'DEPO_SORUMLUSU' | 'TEKNIK_PERSONEL'
const ROLE_IDS: Record<Role, number> = { YONETICI: 1, DEPO_SORUMLUSU: 2, TEKNIK_PERSONEL: 3 }

function me(role: Role) {
  return {
    user_id: 1,
    full_name: 'Ayşe Yılmaz',
    email: 'kullanici@stets.local',
    role: { role_id: ROLE_IDS[role], role_name: role },
  }
}

function product(overrides: Partial<Equipment>): Equipment {
  return {
    equipment_id: 1,
    name: 'Futbol Topu',
    category: { category_id: 1, category_name: 'Toplar' },
    track_type: 'SAYIMLI',
    serial_no: null,
    unit: 'adet',
    stock_qty: 11,
    min_stock: 10,
    faulty_qty: 0,
    stock_state: 'YETERLI',
    status: 'AKTIF',
    has_open_low_stock_alert: false,
    ...overrides,
  }
}

const LOW = product({
  equipment_id: 2,
  name: 'Basketbol Topu',
  stock_qty: 10,
  stock_state: 'DUSUK',
  has_open_low_stock_alert: true,
})

const page = (items: Equipment[]) => ({ items, total: items.length, page: 1, page_size: 20 })
const emptyPage = { items: [], total: 0, page: 1, page_size: 20 }

function open(path: string, role: Role, routes: Record<string, unknown> = {}) {
  const api = mockApi({
    'GET /api/v1/auth/me': me(role),
    'GET /api/v1/categories': [{ category_id: 1, category_name: 'Toplar', description: null }],
    'GET /api/v1/equipment': page([product({}), LOW]),
    'GET /api/v1/equipment/:id/movements': emptyPage,
    ...(routes as Record<string, RouteHandler>),
  })
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', path)
  render(<App />)
  return api
}

const PAGE_LOAD = { timeout: 5000 }
const table = () => screen.findByRole('table', { name: 'Ürün listesi' }, PAGE_LOAD)

function row(name: string) {
  const list = screen.getByRole('table', { name: 'Ürün listesi' })
  return within(list).getByText(name).closest('tr') as HTMLElement
}

describe('Düşük Stok badge and filter (FR-12, [L5])', () => {
  it('shows the Düşük Stok badge for a product at its minimum', async () => {
    open('/stok', 'DEPO_SORUMLUSU')
    await table()

    expect(within(row('Basketbol Topu')).getByText('Düşük Stok')).toBeInTheDocument()
    expect(within(row('Futbol Topu')).getByText('Yeterli')).toBeInTheDocument()
  })

  it.each<Role>(['DEPO_SORUMLUSU', 'YONETICI', 'TEKNIK_PERSONEL'])(
    'lets %s filter the list to Düşük Stok',
    async (role) => {
      const user = userEvent.setup()
      const api = open('/stok', role, {
        'GET /api/v1/equipment': ({ query }: ApiCall) =>
          query.get('stock_state') === 'DUSUK' ? page([LOW]) : page([product({}), LOW]),
      })
      await table()

      await user.selectOptions(screen.getByRole('combobox', { name: 'Stok durumu' }), 'Düşük Stok')

      await waitFor(() => expect(screen.queryByText('Futbol Topu')).not.toBeInTheDocument())
      expect(row('Basketbol Topu')).toBeInTheDocument()
      const last = api.calls.filter((call) => call.path === '/api/v1/equipment').at(-1)
      expect(last?.query.get('stock_state')).toBe('DUSUK')
    },
  )

  it('shows the new badge right after an exit brings the stock to the minimum', async () => {
    const user = userEvent.setup()
    let ball = product({})
    open('/stok', 'DEPO_SORUMLUSU', {
      'GET /api/v1/equipment': () => page([ball]),
      'POST /api/v1/stock-movements': () => {
        ball = product({ stock_qty: 10, stock_state: 'DUSUK', has_open_low_stock_alert: true })
        return { movement: { movement_id: 1 }, equipment: ball }
      },
    })
    await table()
    expect(within(row('Futbol Topu')).getByText('Yeterli')).toBeInTheDocument()

    await user.click(
      within(row('Futbol Topu')).getByRole('button', { name: 'Futbol Topu: stok çıkışı' }),
    )
    const dialog = await screen.findByRole('dialog', { name: 'Stok Çıkışı' })
    await user.type(within(dialog).getByLabelText('Miktar (adet)'), '1')
    await user.click(within(dialog).getByRole('button', { name: 'Çıkışı Kaydet' }))

    await waitFor(() =>
      expect(within(row('Futbol Topu')).getByText('Düşük Stok')).toBeInTheDocument(),
    )
  })

  it('shows the new badge right after the minimum is raised (FR-14)', async () => {
    const user = userEvent.setup()
    let ball = product({ stock_qty: 11, min_stock: 5 })
    const api = open('/stok', 'DEPO_SORUMLUSU', {
      'GET /api/v1/equipment': () => page([ball]),
      'PATCH /api/v1/equipment/:id': ({ body }: ApiCall) => {
        ball = product({
          ...(body as Partial<Equipment>),
          stock_state: 'DUSUK',
          has_open_low_stock_alert: true,
        })
        return ball
      },
    })
    await table()

    await user.click(
      within(row('Futbol Topu')).getByRole('button', { name: 'Futbol Topu: düzenle' }),
    )
    const dialog = await screen.findByRole('dialog', { name: 'Ürünü Düzenle' })
    await user.clear(within(dialog).getByLabelText('Minimum stok'))
    await user.type(within(dialog).getByLabelText('Minimum stok'), '12')
    await user.click(within(dialog).getByRole('button', { name: 'Değişiklikleri Kaydet' }))

    await waitFor(() =>
      expect(within(row('Futbol Topu')).getByText('Düşük Stok')).toBeInTheDocument(),
    )
    expect(api.calls.find((call) => call.method === 'PATCH')?.body).toMatchObject({ min_stock: 12 })
  })
})

describe('Open low-stock alert on Ürün Detayı ([L5])', () => {
  it('says that an alert is open', async () => {
    open('/stok/urunler/2', 'DEPO_SORUMLUSU', { 'GET /api/v1/equipment/:id': LOW })

    expect(
      await screen.findByText('Açık düşük stok uyarısı var.', undefined, PAGE_LOAD),
    ).toBeInTheDocument()
    expect(screen.getAllByText('Düşük Stok').length).toBeGreaterThan(0)
  })

  it('says nothing when no alert is open', async () => {
    open('/stok/urunler/1', 'DEPO_SORUMLUSU', { 'GET /api/v1/equipment/:id': product({}) })

    expect(await screen.findByText('Depodaki stok', undefined, PAGE_LOAD)).toBeInTheDocument()
    expect(screen.queryByText('Açık düşük stok uyarısı var.')).not.toBeInTheDocument()
  })
})
