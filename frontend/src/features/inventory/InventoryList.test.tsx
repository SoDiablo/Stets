import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { apiError, mockApi, type ApiCall, type RouteHandler } from '../../test/api-mock'
import type { Equipment } from './api'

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

const CATEGORIES = [
  { category_id: 1, category_name: 'Toplar', description: null },
  { category_id: 2, category_name: 'Tekstil', description: null },
]

function product(overrides: Partial<Equipment>): Equipment {
  return {
    equipment_id: 1,
    name: 'Futbol Topu',
    category: { category_id: 1, category_name: 'Toplar' },
    track_type: 'SAYIMLI',
    serial_no: null,
    unit: 'adet',
    stock_qty: 50,
    min_stock: 10,
    faulty_qty: 0,
    stock_state: 'YETERLI',
    status: 'AKTIF',
    has_open_low_stock_alert: false,
    ...overrides,
  }
}

const PRODUCTS = [
  product({}),
  product({
    equipment_id: 2,
    name: 'Şort Lacivert',
    category: { category_id: 2, category_name: 'Tekstil' },
    stock_qty: 3,
    stock_state: 'DUSUK',
  }),
]

const page = (items: Equipment[], total = items.length, pageNo = 1) => ({
  items,
  total,
  page: pageNo,
  page_size: 20,
})

function open(role: Role, routes: Record<string, unknown> = {}) {
  const api = mockApi({
    'GET /api/v1/auth/me': me(role),
    'GET /api/v1/categories': CATEGORIES,
    'GET /api/v1/equipment': page(PRODUCTS),
    ...(routes as Record<string, RouteHandler>),
  })
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', '/stok')
  render(<App />)
  return api
}

const PAGE_LOAD = { timeout: 5000 }
const table = () => screen.findByRole('table', { name: 'Ürün listesi' }, PAGE_LOAD)

/** Query string of the latest product-list request. */
function lastListQuery(api: ReturnType<typeof mockApi>): URLSearchParams {
  const calls = api.calls.filter((call) => call.path === '/api/v1/equipment')
  return calls[calls.length - 1].query
}

describe('Ürün / Stok Listesi search and filters (FR-11, [L6])', () => {
  it('shows the design-reference toolbar: search, Tüm Kategoriler, Tüm Durumlar', async () => {
    open('DEPO_SORUMLUSU')
    await table()

    expect(screen.getByRole('searchbox', { name: 'Ürün ara' })).toHaveAttribute(
      'placeholder',
      'Ürün adı veya kategori ara',
    )
    const category = screen.getByRole('combobox', { name: 'Kategori' })
    await waitFor(() =>
      expect(
        within(category)
          .getAllByRole('option')
          .map((option) => option.textContent),
      ).toEqual(['Tüm Kategoriler', 'Toplar', 'Tekstil']),
    )
    expect(
      within(screen.getByRole('combobox', { name: 'Stok durumu' }))
        .getAllByRole('option')
        .map((option) => option.textContent),
    ).toEqual([
      'Tüm Durumlar',
      'Minimumda, altında veya tükendi',
      'Yeterli',
      'Düşük Stok',
      'Tükendi',
    ])
  })

  it('sends the search text to the server after typing stops', async () => {
    const user = userEvent.setup()
    const api = open('DEPO_SORUMLUSU')
    await table()

    await user.type(screen.getByRole('searchbox', { name: 'Ürün ara' }), 'şort')

    // Turkish case rules are applied by the backend in SQL (D-27): the text is sent as typed.
    await waitFor(() => expect(lastListQuery(api).get('q')).toBe('şort'), { timeout: 2000 })
    expect(lastListQuery(api).get('page')).toBe('1')
  })

  it('combines category and stock-state filters in one request', async () => {
    const user = userEvent.setup()
    const api = open('DEPO_SORUMLUSU')
    await table()
    await within(screen.getByRole('combobox', { name: 'Kategori' })).findByRole('option', {
      name: 'Tekstil',
    })

    await user.selectOptions(screen.getByRole('combobox', { name: 'Kategori' }), 'Tekstil')
    await user.selectOptions(screen.getByRole('combobox', { name: 'Stok durumu' }), 'Düşük Stok')

    await waitFor(() => {
      const query = lastListQuery(api)
      expect(query.get('category_id')).toBe('2')
      expect(query.get('stock_state')).toBe('DUSUK')
    })
  })

  it('shows "Sonuç bulunamadı" for filters without matches and clears them', async () => {
    const user = userEvent.setup()
    const api = open('DEPO_SORUMLUSU', {
      'GET /api/v1/equipment': ({ query }: ApiCall) =>
        query.get('stock_state') ? page([]) : page(PRODUCTS),
    })
    await table()

    await user.selectOptions(screen.getByRole('combobox', { name: 'Stok durumu' }), 'Tükendi')

    expect(await screen.findByText('Sonuç bulunamadı')).toBeInTheDocument()
    expect(screen.queryByText('Henüz ürün yok')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Filtreleri Temizle' }))

    expect(await table()).toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'Stok durumu' })).toHaveValue('')
    expect(lastListQuery(api).get('stock_state')).toBeNull()
  })

  it('clears the search box too when the filters are cleared', async () => {
    const user = userEvent.setup()
    open('DEPO_SORUMLUSU', {
      'GET /api/v1/equipment': ({ query }: ApiCall) => (query.get('q') ? page([]) : page(PRODUCTS)),
    })
    await table()

    await user.type(screen.getByRole('searchbox', { name: 'Ürün ara' }), 'yok')
    expect(
      await screen.findByText(/"yok" için eşleşen ürün yok/, undefined, { timeout: 2000 }),
    ).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Filtreleri Temizle' }))

    expect(await table()).toBeInTheDocument()
    expect(screen.getByRole('searchbox', { name: 'Ürün ara' })).toHaveValue('')
  })

  it('keeps the empty state for a list without products and without filters', async () => {
    open('DEPO_SORUMLUSU', { 'GET /api/v1/equipment': page([]) })

    expect(await screen.findByText('Henüz ürün yok', undefined, PAGE_LOAD)).toBeInTheDocument()
    expect(screen.queryByText('Sonuç bulunamadı')).not.toBeInTheDocument()
  })

  it('pages through the results and starts again at page 1 after a filter change', async () => {
    const user = userEvent.setup()
    const api = open('DEPO_SORUMLUSU', {
      'GET /api/v1/equipment': ({ query }: ApiCall) =>
        page(PRODUCTS, 45, Number(query.get('page') ?? 1)),
    })
    await table()
    expect(screen.getByText('45 üründen 1–20 gösteriliyor')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Sayfa 2' }))
    await waitFor(() => expect(lastListQuery(api).get('page')).toBe('2'))
    expect(await screen.findByText('45 üründen 21–40 gösteriliyor')).toBeInTheDocument()

    await user.selectOptions(screen.getByRole('combobox', { name: 'Stok durumu' }), 'Yeterli')
    await waitFor(() => {
      expect(lastListQuery(api).get('stock_state')).toBe('YETERLI')
      expect(lastListQuery(api).get('page')).toBe('1')
    })
  })

  it('shows the error state with a retry button', async () => {
    open('DEPO_SORUMLUSU', {
      'GET /api/v1/equipment': apiError(500, 'INTERNAL_ERROR', 'Beklenmeyen bir hata oluştu.'),
    })

    expect(await screen.findByText('Liste yüklenemedi', undefined, PAGE_LOAD)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Tekrar Dene' })).toBeInTheDocument()
  })

  it('lets the Teknik Personel search and filter the read-only list', async () => {
    const user = userEvent.setup()
    const api = open('TEKNIK_PERSONEL')
    await table()

    await user.selectOptions(screen.getByRole('combobox', { name: 'Stok durumu' }), 'Düşük Stok')

    await waitFor(() => expect(lastListQuery(api).get('stock_state')).toBe('DUSUK'))
    expect(screen.queryByRole('button', { name: 'Yeni Ürün Ekle' })).not.toBeInTheDocument()
  })
})
