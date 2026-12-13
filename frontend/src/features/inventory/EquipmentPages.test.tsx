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
  { category_id: 2, category_name: 'Antrenman Malzemesi', description: null },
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
    faulty_qty: 2,
    stock_state: 'YETERLI',
    status: 'AKTIF',
    has_open_low_stock_alert: false,
    ...overrides,
  }
}

const BALL = product({})
const LOW = product({
  equipment_id: 2,
  name: 'Basketbol Topu',
  stock_qty: 10,
  faulty_qty: 0,
  stock_state: 'DUSUK',
})
const NET = product({
  equipment_id: 3,
  name: 'Kale Filesi',
  category: { category_id: 2, category_name: 'Antrenman Malzemesi' },
  track_type: 'SERINO',
  serial_no: 'KF-2026-014',
  stock_qty: 1,
  min_stock: 0,
  faulty_qty: 0,
  status: 'PASIF',
})
const PRODUCTS = [BALL, LOW, NET]

const page = (items: Equipment[]) => ({ items, total: items.length, page: 1, page_size: 20 })

function open(path: string, role: Role, routes: Record<string, unknown> = {}) {
  const api = mockApi({
    'GET /api/v1/auth/me': me(role),
    'GET /api/v1/categories': CATEGORIES,
    'GET /api/v1/equipment': page(PRODUCTS),
    'GET /api/v1/equipment/:id': ({ params }: ApiCall) =>
      PRODUCTS.find((item) => item.equipment_id === Number(params.id)) ??
      apiError(404, 'NOT_FOUND', 'Ürün bulunamadı.'),
    // Ürün Detayı loads the product's movement history ([L4] #12).
    'GET /api/v1/equipment/:id/movements': { items: [], total: 0, page: 1, page_size: 20 },
    ...(routes as Record<string, RouteHandler>),
  })
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', path)
  render(<App />)
  return api
}

// Pages load lazily; under a parallel test run the first load can take longer than 1 s.
const PAGE_LOAD = { timeout: 5000 }
const table = () => screen.findByRole('table', { name: 'Ürün listesi' }, PAGE_LOAD)

function row(name: string) {
  const list = screen.getByRole('table', { name: 'Ürün listesi' })
  return within(list).getByText(name).closest('tr') as HTMLElement
}

async function openCreateForm() {
  const user = userEvent.setup()
  await table()
  await user.click(screen.getAllByRole('button', { name: 'Yeni Ürün Ekle' })[0])
  const dialog = await screen.findByRole('dialog', { name: 'Yeni Ürün Ekle' })
  // Wait for the category options.
  await within(dialog).findByRole('option', { name: 'Toplar' })
  return { user, dialog }
}

describe('Ürün / Stok Listesi (FR-06, [L3])', () => {
  it('lists the products with the design reference columns for the Depo Sorumlusu', async () => {
    open('/stok', 'DEPO_SORUMLUSU')
    const list = await table()

    expect(
      within(list)
        .getAllByRole('columnheader')
        .map((th) => th.textContent),
    ).toEqual(['Ürün Adı', 'Kategori', 'Stok', 'Min. Stok', 'Arızalı', 'Durum', 'İşlemler'])
    expect(within(row('Futbol Topu')).getByText('Yeterli')).toBeInTheDocument()
    expect(within(row('Basketbol Topu')).getByText('Düşük Stok')).toBeInTheDocument()
    // Serial number as sub-line; a passive product shows "Pasif" and "Aktifleştir".
    expect(within(row('Kale Filesi')).getByText('Seri No: KF-2026-014')).toBeInTheDocument()
    expect(within(row('Kale Filesi')).getByText('Pasif')).toBeInTheDocument()
    expect(
      within(row('Kale Filesi')).getByRole('button', { name: 'Kale Filesi: aktifleştir' }),
    ).toBeInTheDocument()
    expect(
      within(row('Futbol Topu')).getByRole('button', { name: 'Futbol Topu: pasife al' }),
    ).toBeInTheDocument()
    expect(within(row('Futbol Topu')).getByRole('link', { name: 'Futbol Topu' })).toHaveAttribute(
      'href',
      '/stok/urunler/1',
    )
    // No delete (FR-06, D-14).
    expect(screen.queryByRole('button', { name: /sil/i })).not.toBeInTheDocument()
    expect(screen.getByText('3 üründen 1–3 gösteriliyor')).toBeInTheDocument()
  })

  it.each<Role>(['YONETICI', 'TEKNIK_PERSONEL'])('is read-only for %s', async (role) => {
    open('/stok', role)
    const list = await table()

    expect(within(list).getByText('Futbol Topu')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Yeni Ürün Ekle' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /düzenle|pasife al|aktifleştir/i })).toBeNull()
    expect(
      within(list)
        .getAllByRole('columnheader')
        .map((th) => th.textContent),
    ).not.toContain('İşlemler')
  })

  it('adds a counted product with an initial quantity and reloads the list', async () => {
    let items = PRODUCTS
    const api = open('/stok', 'DEPO_SORUMLUSU', {
      'GET /api/v1/equipment': () => page(items),
      'POST /api/v1/equipment': ({ body }: ApiCall) => {
        const created = product({ equipment_id: 9, name: 'Antrenman Konisi', stock_qty: 40 })
        items = [...PRODUCTS, created]
        return { ...created, sent: body }
      },
    })
    const { user, dialog } = await openCreateForm()

    await user.type(within(dialog).getByLabelText('Ürün adı'), '  Antrenman   Konisi ')
    await user.selectOptions(within(dialog).getByLabelText('Kategori'), 'Toplar')
    await user.clear(within(dialog).getByLabelText('Minimum stok'))
    await user.type(within(dialog).getByLabelText('Minimum stok'), '5')
    await user.clear(within(dialog).getByLabelText('Başlangıç miktarı'))
    await user.type(within(dialog).getByLabelText('Başlangıç miktarı'), '40')
    expect(within(dialog).queryByLabelText('Seri numarası')).not.toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Ürünü Kaydet' }))

    await waitFor(() => expect(row('Antrenman Konisi')).toBeInTheDocument())
    expect(api.calls.find((call) => call.method === 'POST')?.body).toEqual({
      name: 'Antrenman Konisi',
      category_id: 1,
      track_type: 'SAYIMLI',
      serial_no: null,
      unit: 'adet',
      min_stock: 5,
      initial_qty: 40,
    })
    expect(screen.getByText('Ürün eklendi: Antrenman Konisi. Stok: 40 adet.')).toBeInTheDocument()
  })

  it('adds a serial-numbered unit: serial number required, unit fixed to adet', async () => {
    const api = open('/stok', 'DEPO_SORUMLUSU', {
      'POST /api/v1/equipment': () => product({ equipment_id: 9, name: 'Kale Filesi 2' }),
    })
    const { user, dialog } = await openCreateForm()

    await user.type(within(dialog).getByLabelText('Ürün adı'), 'Kale Filesi 2')
    await user.selectOptions(within(dialog).getByLabelText('Kategori'), 'Antrenman Malzemesi')
    await user.selectOptions(within(dialog).getByLabelText('Takip türü'), 'Seri Numaralı')
    expect(within(dialog).getByLabelText('Birim')).toHaveAttribute('readonly')
    expect(within(dialog).getByLabelText('Birim')).toHaveValue('adet')
    await user.clear(within(dialog).getByLabelText('Başlangıç miktarı'))
    await user.type(within(dialog).getByLabelText('Başlangıç miktarı'), '2')
    await user.click(within(dialog).getByRole('button', { name: 'Ürünü Kaydet' }))

    expect(
      await within(dialog).findByText('Seri numaralı ürün için seri numarası zorunludur.'),
    ).toBeInTheDocument()
    expect(
      within(dialog).getByText('Seri numaralı ürünün başlangıç miktarı 0 veya 1 olabilir.'),
    ).toBeInTheDocument()
    expect(api.calls.some((call) => call.method === 'POST')).toBe(false)

    await user.type(within(dialog).getByLabelText('Seri numarası'), 'KF-2026-015')
    await user.clear(within(dialog).getByLabelText('Başlangıç miktarı'))
    await user.type(within(dialog).getByLabelText('Başlangıç miktarı'), '1')
    await user.click(within(dialog).getByRole('button', { name: 'Ürünü Kaydet' }))

    await waitFor(() =>
      expect(api.calls.find((call) => call.method === 'POST')?.body).toEqual({
        name: 'Kale Filesi 2',
        category_id: 2,
        track_type: 'SERINO',
        serial_no: 'KF-2026-015',
        unit: 'adet',
        min_stock: 0,
        initial_qty: 1,
      }),
    )
  })

  it.each(['-1', '2.5', 'abc'])(
    'rejects the minimum stock %s before sending (BR-02)',
    async (value) => {
      const api = open('/stok', 'DEPO_SORUMLUSU')
      const { user, dialog } = await openCreateForm()

      await user.type(within(dialog).getByLabelText('Ürün adı'), 'Top')
      await user.selectOptions(within(dialog).getByLabelText('Kategori'), 'Toplar')
      await user.clear(within(dialog).getByLabelText('Minimum stok'))
      await user.type(within(dialog).getByLabelText('Minimum stok'), value)
      await user.click(within(dialog).getByRole('button', { name: 'Ürünü Kaydet' }))

      expect(
        await within(dialog).findByText('Minimum stok 0 veya daha büyük tam sayı olmalıdır.'),
      ).toBeInTheDocument()
      expect(api.calls.some((call) => call.method === 'POST')).toBe(false)
    },
  )

  it('requires name and category', async () => {
    const api = open('/stok', 'DEPO_SORUMLUSU')
    const { user, dialog } = await openCreateForm()

    await user.click(within(dialog).getByRole('button', { name: 'Ürünü Kaydet' }))

    expect(await within(dialog).findByText('Ürün adı zorunludur.')).toBeInTheDocument()
    expect(within(dialog).getByText('Kategori seçin.')).toBeInTheDocument()
    expect(api.calls.some((call) => call.method === 'POST')).toBe(false)
  })

  it('shows a duplicate serial number (409) under the serial field', async () => {
    open('/stok', 'DEPO_SORUMLUSU', {
      'POST /api/v1/equipment': apiError(
        409,
        'CONFLICT',
        'Bu seri numarası başka bir üründe kayıtlı.',
        { details: { fields: { serial_no: 'Bu seri numarası başka bir üründe kayıtlı.' } } },
      ),
    })
    const { user, dialog } = await openCreateForm()

    await user.type(within(dialog).getByLabelText('Ürün adı'), 'Kale Filesi')
    await user.selectOptions(within(dialog).getByLabelText('Kategori'), 'Toplar')
    await user.selectOptions(within(dialog).getByLabelText('Takip türü'), 'Seri Numaralı')
    await user.type(within(dialog).getByLabelText('Seri numarası'), 'kf-2026-014')
    await user.click(within(dialog).getByRole('button', { name: 'Ürünü Kaydet' }))

    expect(
      await within(dialog).findByText('Bu seri numarası başka bir üründe kayıtlı.'),
    ).toBeInTheDocument()
    expect(within(dialog).getByLabelText('Seri numarası')).toHaveAttribute('aria-invalid', 'true')
  })

  it('edits a product and never sends the stock', async () => {
    const user = userEvent.setup()
    const api = open('/stok', 'DEPO_SORUMLUSU', {
      'PATCH /api/v1/equipment/:id': ({ body }: ApiCall) => ({ ...BALL, ...(body as object) }),
    })
    await table()

    await user.click(
      within(row('Futbol Topu')).getByRole('button', { name: 'Futbol Topu: düzenle' }),
    )
    const dialog = await screen.findByRole('dialog', { name: 'Ürünü Düzenle' })
    expect(within(dialog).getByLabelText('Ürün adı')).toHaveValue('Futbol Topu')
    expect(within(dialog).queryByLabelText('Başlangıç miktarı')).not.toBeInTheDocument()
    expect(within(dialog).queryByLabelText('Takip türü')).not.toBeInTheDocument()
    await user.clear(within(dialog).getByLabelText('Minimum stok'))
    await user.type(within(dialog).getByLabelText('Minimum stok'), '12')
    await user.click(within(dialog).getByRole('button', { name: 'Değişiklikleri Kaydet' }))

    await waitFor(() =>
      expect(api.calls.find((call) => call.method === 'PATCH')).toMatchObject({
        path: '/api/v1/equipment/1',
        body: { name: 'Futbol Topu', category_id: 1, unit: 'adet', min_stock: 12 },
      }),
    )
    expect(screen.getByText('Değişiklikler kaydedildi: Futbol Topu.')).toBeInTheDocument()
  })

  it('asks before making a product passive, then sends PASIF', async () => {
    const user = userEvent.setup()
    const api = open('/stok', 'DEPO_SORUMLUSU', {
      'PATCH /api/v1/equipment/:id/status': ({ body }: ApiCall) => ({
        ...BALL,
        ...(body as object),
      }),
    })
    await table()

    await user.click(
      within(row('Futbol Topu')).getByRole('button', { name: 'Futbol Topu: pasife al' }),
    )
    const dialog = await screen.findByRole('dialog', { name: 'Ürün pasife alınsın mı?' })
    expect(within(dialog).getByText(/zimmet ve stok çıkışı için seçilemez/)).toBeInTheDocument()
    expect(api.calls.some((call) => call.method === 'PATCH')).toBe(false)
    await user.click(within(dialog).getByRole('button', { name: 'Pasife Al' }))

    await waitFor(() =>
      expect(api.calls.find((call) => call.method === 'PATCH')).toMatchObject({
        path: '/api/v1/equipment/1/status',
        body: { status: 'PASIF' },
      }),
    )
    expect(await screen.findByText('Futbol Topu pasife alındı.')).toBeInTheDocument()
  })

  it('activates a passive product directly', async () => {
    const user = userEvent.setup()
    const api = open('/stok', 'DEPO_SORUMLUSU', {
      'PATCH /api/v1/equipment/:id/status': ({ body }: ApiCall) => ({
        ...NET,
        ...(body as object),
      }),
    })
    await table()

    await user.click(
      within(row('Kale Filesi')).getByRole('button', { name: 'Kale Filesi: aktifleştir' }),
    )

    await waitFor(() =>
      expect(api.calls.find((call) => call.method === 'PATCH')).toMatchObject({
        path: '/api/v1/equipment/3/status',
        body: { status: 'AKTIF' },
      }),
    )
    expect(await screen.findByText('Kale Filesi yeniden aktif.')).toBeInTheDocument()
  })

  it('shows the empty state with the add action', async () => {
    open('/stok', 'DEPO_SORUMLUSU', { 'GET /api/v1/equipment': page([]) })

    expect(await screen.findByText('Henüz ürün yok', undefined, PAGE_LOAD)).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Yeni Ürün Ekle' })).toHaveLength(2)
  })

  it('shows the error state with a retry button', async () => {
    open('/stok', 'DEPO_SORUMLUSU', {
      'GET /api/v1/equipment': apiError(500, 'INTERNAL_ERROR', 'Beklenmeyen bir hata oluştu.'),
    })

    expect(await screen.findByText('Liste yüklenemedi', undefined, PAGE_LOAD)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Tekrar Dene' })).toBeInTheDocument()
  })
})

describe('Ürün Detayı (FR-06, [L3])', () => {
  it('shows stock, minimum and faulty units but never assigned quantities', async () => {
    open('/stok/urunler/1', 'DEPO_SORUMLUSU')

    expect(
      await screen.findByRole('heading', { name: 'Futbol Topu', level: 1 }, PAGE_LOAD),
    ).toBeInTheDocument()
    const facts = screen.getByText('Depodaki stok').closest('dl') as HTMLElement
    const value = (term: string) => within(facts).getByText(term).nextElementSibling?.textContent
    expect(value('Kategori')).toBe('Toplar')
    expect(value('Depodaki stok')).toBe('50 adet')
    expect(value('Minimum stok')).toBe('10 adet')
    expect(value('Arızalı')).toBe('2 adet')
    expect(value('Stok durumu')).toBe('Yeterli')
    // Assigned quantities belong to the assignments module (integration-map §1).
    expect(within(facts).queryByText(/zimmet/i)).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Düzenle' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Pasife Al' })).toBeInTheDocument()
  })

  it('is read-only for the Teknik Personel', async () => {
    open('/stok/urunler/3', 'TEKNIK_PERSONEL')

    expect(await screen.findByText('KF-2026-014', undefined, PAGE_LOAD)).toBeInTheDocument()
    expect(screen.getByText('Seri Numaralı')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /düzenle|pasife al|aktifleştir/i })).toBeNull()
  })

  it('shows "Ürün bulunamadı" for an unknown product', async () => {
    open('/stok/urunler/999', 'DEPO_SORUMLUSU')

    expect(
      await screen.findByRole('heading', { name: 'Ürün bulunamadı', level: 1 }, PAGE_LOAD),
    ).toBeInTheDocument()
  })
})
