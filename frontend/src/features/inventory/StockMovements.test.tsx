import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { apiError, mockApi, type ApiCall, type RouteHandler } from '../../test/api-mock'
import type { Equipment, StockMovement } from './api'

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
    stock_qty: 50,
    min_stock: 10,
    faulty_qty: 0,
    stock_state: 'YETERLI',
    status: 'AKTIF',
    has_open_low_stock_alert: false,
    ...overrides,
  }
}

const BALL = product({})
const EMPTY = product({ equipment_id: 2, name: 'Krampon 42', stock_qty: 0, stock_state: 'TUKENDI' })
const PRODUCTS = [BALL, EMPTY]

function movement(overrides: Partial<StockMovement>): StockMovement {
  return {
    movement_id: 1,
    equipment_id: 1,
    equipment_name: 'Futbol Topu',
    unit: 'adet',
    movement_type: 'GIRIS',
    direction: null,
    quantity: 12,
    movement_date: '2026-12-12T09:15:00Z',
    user_id: 2,
    user_name: 'Ahmet Demir',
    note: 'Yeni sevkiyat',
    assignment_id: null,
    fault_id: null,
    ...overrides,
  }
}

const MOVEMENTS = [
  movement({
    movement_id: 3,
    movement_type: 'DUZELTME',
    direction: 'EKSI',
    quantity: 2,
    note: 'Sayım farkı',
  }),
  movement({ movement_id: 2, movement_type: 'CIKIS', quantity: 5, note: null }),
  movement({ movement_id: 1 }),
]

const page = <T,>(items: T[]) => ({ items, total: items.length, page: 1, page_size: 20 })

function open(path: string, role: Role, routes: Record<string, unknown> = {}) {
  const api = mockApi({
    'GET /api/v1/auth/me': me(role),
    'GET /api/v1/categories': [],
    'GET /api/v1/equipment': page(PRODUCTS),
    'GET /api/v1/equipment/:id': ({ params }: ApiCall) =>
      PRODUCTS.find((item) => item.equipment_id === Number(params.id)),
    'GET /api/v1/equipment/:id/movements': page(MOVEMENTS),
    'GET /api/v1/stock-movements': page(MOVEMENTS),
    ...(routes as Record<string, RouteHandler>),
  })
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', path)
  render(<App />)
  return api
}

const PAGE_LOAD = { timeout: 5000 }
const productTable = () => screen.findByRole('table', { name: 'Ürün listesi' }, PAGE_LOAD)

function row(tableName: string, text: string) {
  const table = screen.getByRole('table', { name: tableName })
  return within(table).getByText(text).closest('tr') as HTMLElement
}

async function openMovementForm(name: string, action: 'stok girişi' | 'stok çıkışı') {
  const user = userEvent.setup()
  await productTable()
  await user.click(
    within(row('Ürün listesi', name)).getByRole('button', { name: `${name}: ${action}` }),
  )
  const title = action === 'stok girişi' ? 'Stok Girişi' : 'Stok Çıkışı'
  const dialog = await screen.findByRole('dialog', { name: title })
  return { user, dialog }
}

describe('Stok Girişi / Çıkışı from the product list (FR-08, FR-10, [L4])', () => {
  it('offers entry and exit per row; no exit from an empty product', async () => {
    open('/stok', 'DEPO_SORUMLUSU')
    await productTable()

    const ball = row('Ürün listesi', 'Futbol Topu')
    const empty = row('Ürün listesi', 'Krampon 42')
    expect(within(ball).getByRole('button', { name: 'Futbol Topu: stok girişi' })).toBeEnabled()
    expect(within(ball).getByRole('button', { name: 'Futbol Topu: stok çıkışı' })).toBeEnabled()
    expect(within(empty).getByRole('button', { name: 'Krampon 42: stok çıkışı' })).toBeDisabled()
  })

  it('records an entry, shows the new stock and reloads the list (FR-09)', async () => {
    let stock = 50
    const api = open('/stok', 'DEPO_SORUMLUSU', {
      'GET /api/v1/equipment': () => page([product({ stock_qty: stock }), EMPTY]),
      'POST /api/v1/stock-movements': ({ body }: ApiCall) => {
        stock += (body as { quantity: number }).quantity
        return { movement: movement({}), equipment: product({ stock_qty: stock }) }
      },
    })
    const { user, dialog } = await openMovementForm('Futbol Topu', 'stok girişi')
    expect(within(dialog).getByText(/Mevcut stok:/)).toHaveTextContent('Mevcut stok: 50 adet')

    await user.type(within(dialog).getByLabelText('Miktar (adet)'), '12')
    await user.type(within(dialog).getByLabelText('Açıklama'), ' Yeni   sevkiyat ')
    await user.click(within(dialog).getByRole('button', { name: 'Girişi Kaydet' }))

    expect(
      await screen.findByText('Stok girişi kaydedildi. Güncel stok: 62 adet.'),
    ).toBeInTheDocument()
    expect(api.calls.find((call) => call.method === 'POST')?.body).toEqual({
      equipment_id: 1,
      movement_type: 'GIRIS',
      quantity: 12,
      direction: null,
      note: 'Yeni sevkiyat',
    })
    await waitFor(() =>
      expect(within(row('Ürün listesi', 'Futbol Topu')).getByText('62')).toBeInTheDocument(),
    )
  })

  it('blocks an exit larger than the stock before sending (FR-10)', async () => {
    const api = open('/stok', 'DEPO_SORUMLUSU')
    const { user, dialog } = await openMovementForm('Futbol Topu', 'stok çıkışı')

    await user.type(within(dialog).getByLabelText('Miktar (adet)'), '51')
    await user.click(within(dialog).getByRole('button', { name: 'Çıkışı Kaydet' }))

    expect(
      await within(dialog).findByText(
        'Mevcut stoktan fazla çıkış yapılamaz. Mevcut stok: 50 adet.',
      ),
    ).toBeInTheDocument()
    expect(api.calls.some((call) => call.method === 'POST')).toBe(false)
  })

  it.each(['0', '-1', '2.5', 'abc'])('rejects the quantity %s before sending', async (value) => {
    const api = open('/stok', 'DEPO_SORUMLUSU')
    const { user, dialog } = await openMovementForm('Futbol Topu', 'stok girişi')

    await user.type(within(dialog).getByLabelText('Miktar (adet)'), value)
    await user.click(within(dialog).getByRole('button', { name: 'Girişi Kaydet' }))

    expect(
      await within(dialog).findByText('Miktar 1 veya daha büyük tam sayı olmalıdır.'),
    ).toBeInTheDocument()
    expect(api.calls.some((call) => call.method === 'POST')).toBe(false)
  })

  it('shows the server rule when the stock changed meanwhile (409 BR-01)', async () => {
    open('/stok', 'DEPO_SORUMLUSU', {
      'POST /api/v1/stock-movements': apiError(
        409,
        'BUSINESS_RULE',
        'Mevcut stoktan fazla çıkış yapılamaz.',
        { rule: 'BR-01', details: { available: 3, requested: 5 } },
      ),
    })
    const { user, dialog } = await openMovementForm('Futbol Topu', 'stok çıkışı')

    await user.type(within(dialog).getByLabelText('Miktar (adet)'), '5')
    await user.click(within(dialog).getByRole('button', { name: 'Çıkışı Kaydet' }))

    const alert = await within(dialog).findByRole('alert')
    expect(alert).toHaveTextContent('Mevcut stoktan fazla çıkış yapılamaz.')
    expect(alert).toHaveTextContent('BR-01')
  })
})

describe('Stok Düzeltme and history on Ürün Detayı ([L4])', () => {
  it('needs a direction and a note, then sends the correction', async () => {
    const user = userEvent.setup()
    const api = open('/stok/urunler/1', 'DEPO_SORUMLUSU', {
      'POST /api/v1/stock-movements': () => ({
        movement: movement({ movement_type: 'DUZELTME', direction: 'EKSI', quantity: 2 }),
        equipment: product({ stock_qty: 48 }),
      }),
    })
    await user.click(await screen.findByRole('button', { name: 'Stok Düzeltme' }, PAGE_LOAD))
    const dialog = await screen.findByRole('dialog', { name: 'Stok Düzeltme' })

    await user.type(within(dialog).getByLabelText('Miktar (adet)'), '2')
    await user.click(within(dialog).getByRole('button', { name: 'Düzeltmeyi Kaydet' }))
    expect(
      await within(dialog).findByText('Düzeltme için yön seçin (artır veya azalt).'),
    ).toBeInTheDocument()
    expect(within(dialog).getByText('Düzeltme için açıklama zorunludur.')).toBeInTheDocument()
    expect(api.calls.some((call) => call.method === 'POST')).toBe(false)

    await user.selectOptions(within(dialog).getByLabelText('Yön'), 'Azalt (−)')
    await user.type(within(dialog).getByLabelText('Açıklama'), 'Sayım farkı')
    await user.click(within(dialog).getByRole('button', { name: 'Düzeltmeyi Kaydet' }))

    await waitFor(() =>
      expect(api.calls.find((call) => call.method === 'POST')?.body).toEqual({
        equipment_id: 1,
        movement_type: 'DUZELTME',
        quantity: 2,
        direction: 'EKSI',
        note: 'Sayım farkı',
      }),
    )
    expect(
      await screen.findByText('Stok düzeltmesi kaydedildi. Güncel stok: 48 adet.'),
    ).toBeInTheDocument()
  })

  it("shows the product's history with signed quantities, user and note", async () => {
    const api = open('/stok/urunler/1', 'DEPO_SORUMLUSU')

    const history = await screen.findByRole('table', { name: 'Ürünün stok hareketleri' }, PAGE_LOAD)
    expect(
      within(history)
        .getAllByRole('columnheader')
        .map((th) => th.textContent),
    ).toEqual(['Tarih', 'Hareket', 'Miktar', 'Kullanıcı', 'Açıklama'])
    const correction = within(history).getByText('Sayım farkı').closest('tr') as HTMLElement
    expect(within(correction).getByText('Düzeltme')).toBeInTheDocument()
    expect(within(correction).getByText('−2 adet')).toBeInTheDocument()
    expect(within(correction).getByText('Ahmet Demir')).toBeInTheDocument()
    expect(within(correction).getByText('12.12.2026 12:15')).toBeInTheDocument()
    expect(within(history).getByText('+12 adet')).toBeInTheDocument()
    expect(api.calls.some((call) => call.path === '/api/v1/equipment/1/movements')).toBe(true)
  })

  it('lets the Yönetici read the history but not move stock', async () => {
    open('/stok/urunler/1', 'YONETICI')

    expect(
      await screen.findByRole('table', { name: 'Ürünün stok hareketleri' }, PAGE_LOAD),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Stok (Girişi|Çıkışı|Düzeltme)/ })).toBeNull()
  })

  it('shows no history to the Teknik Personel and does not load it', async () => {
    const api = open('/stok/urunler/1', 'TEKNIK_PERSONEL')

    expect(await screen.findByText('Depodaki stok', undefined, PAGE_LOAD)).toBeInTheDocument()
    expect(screen.queryByRole('table', { name: 'Ürünün stok hareketleri' })).toBeNull()
    expect(api.calls.some((call) => call.path.endsWith('/movements'))).toBe(false)
  })
})

describe('Stok Hareketleri tab (FR-08, [L4])', () => {
  it('lists every movement with the product and filters by type', async () => {
    const user = userEvent.setup()
    const api = open('/stok/hareketler', 'DEPO_SORUMLUSU')

    const table = await screen.findByRole('table', { name: 'Stok hareketleri' }, PAGE_LOAD)
    expect(
      within(table)
        .getAllByRole('columnheader')
        .map((th) => th.textContent),
    ).toEqual(['Tarih', 'Ürün', 'Hareket', 'Miktar', 'Kullanıcı', 'Açıklama'])
    expect(within(table).getByText('−5 adet')).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Stok Hareketleri' })).toHaveAttribute(
      'aria-selected',
      'true',
    )

    await user.selectOptions(screen.getByLabelText('Hareket türü'), 'Çıkış')

    await waitFor(() =>
      expect(
        api.calls.some(
          (call) =>
            call.path === '/api/v1/stock-movements' && call.query.get('movement_type') === 'CIKIS',
        ),
      ).toBe(true),
    )
  })

  it('shows the empty state when there are no movements', async () => {
    open('/stok/hareketler', 'YONETICI', { 'GET /api/v1/stock-movements': page([]) })

    expect(
      await screen.findByText('Henüz stok hareketi yok', undefined, PAGE_LOAD),
    ).toBeInTheDocument()
  })

  it('is not offered to the Teknik Personel', async () => {
    const api = open('/stok/hareketler', 'TEKNIK_PERSONEL')

    expect(
      await screen.findByText('Bu sayfaya erişim yetkiniz yok', undefined, PAGE_LOAD),
    ).toBeInTheDocument()
    expect(api.calls.some((call) => call.path === '/api/v1/stock-movements')).toBe(false)
  })

  it('hides the tab from the Teknik Personel on the product list', async () => {
    open('/stok', 'TEKNIK_PERSONEL')

    expect(await screen.findByRole('tab', { name: 'Ürünler' }, PAGE_LOAD)).toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: 'Stok Hareketleri' })).toBeNull()
  })
})
