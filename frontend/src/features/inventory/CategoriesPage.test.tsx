import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { apiError, mockApi, type RouteHandler } from '../../test/api-mock'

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
  { category_id: 1, category_name: 'Forma', description: null },
  { category_id: 2, category_name: 'Krampon', description: 'Futbol ayakkabısı' },
  { category_id: 3, category_name: 'Top', description: null },
]

function open(path: string, role: Role, routes: Record<string, unknown> = {}) {
  const api = mockApi({
    'GET /api/v1/auth/me': me(role),
    'GET /api/v1/categories': CATEGORIES,
    // The Ürünler tab (/stok) loads the product list ([L3] #11).
    'GET /api/v1/equipment': { items: [], total: 0, page: 1, page_size: 20 },
    ...(routes as Record<string, RouteHandler>),
  })
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', path)
  render(<App />)
  return api
}

// Pages load lazily; under a parallel test run the first load can take longer than 1 s.
const PAGE_LOAD = { timeout: 5000 }
const table = () => screen.findByRole('table', { name: 'Kategori listesi' }, PAGE_LOAD)

function row(name: string) {
  const list = screen.getByRole('table', { name: 'Kategori listesi' })
  return within(list).getByText(name).closest('tr') as HTMLElement
}

describe('Kategoriler (FR-07, [L2])', () => {
  it('lists the categories with name and description for the Depo Sorumlusu', async () => {
    open('/stok/kategoriler', 'DEPO_SORUMLUSU')
    const list = await table()

    expect(
      within(list)
        .getAllByRole('columnheader')
        .map((th) => th.textContent),
    ).toEqual(['Kategori Adı', 'Açıklama', 'İşlemler'])
    expect(within(row('Krampon')).getByText('Futbol ayakkabısı')).toBeInTheDocument()
    expect(within(row('Krampon')).getByRole('button', { name: 'Krampon: düzenle' })).toBeVisible()
    expect(screen.getByRole('button', { name: 'Yeni Kategori' })).toBeInTheDocument()
    // No delete (P-04).
    expect(screen.queryByRole('button', { name: /sil|pasife/i })).not.toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Kategoriler' })).toHaveAttribute(
      'aria-selected',
      'true',
    )
  })

  it('lets the Yönetici read but not add or edit', async () => {
    open('/stok/kategoriler', 'YONETICI')
    const list = await table()

    expect(within(list).getByText('Top')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Yeni Kategori' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /düzenle/ })).not.toBeInTheDocument()
    expect(
      within(list)
        .getAllByRole('columnheader')
        .map((th) => th.textContent),
    ).toEqual(['Kategori Adı', 'Açıklama'])
  })

  it('shows no category screen to the Teknik Personel and does not load the list', async () => {
    const api = open('/stok/kategoriler', 'TEKNIK_PERSONEL')

    expect(
      await screen.findByText('Bu sayfaya erişim yetkiniz yok', undefined, PAGE_LOAD),
    ).toBeInTheDocument()
    expect(api.calls.some((call) => call.path === '/api/v1/categories')).toBe(false)
  })

  it('hides the Kategoriler tab from the Teknik Personel on the stock page', async () => {
    open('/stok', 'TEKNIK_PERSONEL')

    expect(await screen.findByRole('tab', { name: 'Ürünler' }, PAGE_LOAD)).toBeInTheDocument()
    expect(screen.queryByRole('tab', { name: 'Kategoriler' })).not.toBeInTheDocument()
  })

  it('switches from Ürünler to Kategoriler with the tab', async () => {
    const user = userEvent.setup()
    open('/stok', 'DEPO_SORUMLUSU')

    await user.click(await screen.findByRole('tab', { name: 'Kategoriler' }, PAGE_LOAD))

    expect(await table()).toBeInTheDocument()
    expect(window.location.pathname).toBe('/stok/kategoriler')
  })

  it('adds a category and reloads the list', async () => {
    const user = userEvent.setup()
    let list = CATEGORIES
    const api = open('/stok/kategoriler', 'DEPO_SORUMLUSU', {
      'GET /api/v1/categories': () => list,
      'POST /api/v1/categories': ({ body }: { body: unknown }) => {
        const created = { category_id: 4, ...(body as object) }
        list = [...CATEGORIES, created as (typeof CATEGORIES)[number]]
        return created
      },
    })
    await table()

    await user.click(screen.getByRole('button', { name: 'Yeni Kategori' }))
    const dialog = await screen.findByRole('dialog', { name: 'Yeni Kategori' })
    await user.type(within(dialog).getByLabelText('Kategori adı'), '  Antrenman   Malzemesi ')
    await user.click(within(dialog).getByRole('button', { name: 'Kategoriyi Ekle' }))

    await waitFor(() => expect(row('Antrenman Malzemesi')).toBeInTheDocument())
    const post = api.calls.find((call) => call.method === 'POST')
    expect(post?.body).toEqual({ category_name: 'Antrenman Malzemesi', description: null })
    expect(screen.getByText('Kategori eklendi: Antrenman Malzemesi.')).toBeInTheDocument()
  })

  it('requires a name before sending', async () => {
    const user = userEvent.setup()
    const api = open('/stok/kategoriler', 'DEPO_SORUMLUSU')
    await table()

    await user.click(screen.getByRole('button', { name: 'Yeni Kategori' }))
    const dialog = await screen.findByRole('dialog', { name: 'Yeni Kategori' })
    await user.type(within(dialog).getByLabelText('Kategori adı'), '   ')
    await user.click(within(dialog).getByRole('button', { name: 'Kategoriyi Ekle' }))

    expect(await within(dialog).findByText('Kategori adı zorunludur.')).toBeInTheDocument()
    expect(api.calls.some((call) => call.method === 'POST')).toBe(false)
  })

  it('shows a duplicate name (409, Turkish case rules) under the name field', async () => {
    const user = userEvent.setup()
    open('/stok/kategoriler', 'DEPO_SORUMLUSU', {
      'POST /api/v1/categories': apiError(
        409,
        'CONFLICT',
        'Bu adla kayıtlı bir kategori zaten var.',
        {
          details: { fields: { category_name: 'Bu adla kayıtlı bir kategori zaten var.' } },
        },
      ),
    })
    await table()

    await user.click(screen.getByRole('button', { name: 'Yeni Kategori' }))
    const dialog = await screen.findByRole('dialog', { name: 'Yeni Kategori' })
    await user.type(within(dialog).getByLabelText('Kategori adı'), 'TOP')
    await user.click(within(dialog).getByRole('button', { name: 'Kategoriyi Ekle' }))

    expect(
      await within(dialog).findByText('Bu adla kayıtlı bir kategori zaten var.'),
    ).toBeInTheDocument()
    expect(within(dialog).getByLabelText('Kategori adı')).toHaveAttribute('aria-invalid', 'true')
  })

  it('edits a category and sends only the form fields', async () => {
    const user = userEvent.setup()
    const api = open('/stok/kategoriler', 'DEPO_SORUMLUSU', {
      'PATCH /api/v1/categories/:id': ({
        params,
        body,
      }: {
        params: { id: string }
        body: unknown
      }) => ({
        category_id: Number(params.id),
        ...(body as object),
      }),
    })
    await table()

    await user.click(within(row('Krampon')).getByRole('button', { name: 'Krampon: düzenle' }))
    const dialog = await screen.findByRole('dialog', { name: 'Kategoriyi Düzenle' })
    expect(within(dialog).getByLabelText('Kategori adı')).toHaveValue('Krampon')
    const description = within(dialog).getByLabelText('Açıklama')
    expect(description).toHaveValue('Futbol ayakkabısı')
    await user.clear(description)
    await user.click(within(dialog).getByRole('button', { name: 'Değişiklikleri Kaydet' }))

    await waitFor(() =>
      expect(api.calls.find((call) => call.method === 'PATCH')).toMatchObject({
        path: '/api/v1/categories/2',
        body: { category_name: 'Krampon', description: null },
      }),
    )
  })

  it('shows the empty state with the add action', async () => {
    open('/stok/kategoriler', 'DEPO_SORUMLUSU', { 'GET /api/v1/categories': [] })

    expect(await screen.findByText('Henüz kategori yok', undefined, PAGE_LOAD)).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Yeni Kategori' })).toHaveLength(2)
  })

  it('shows the error state with a retry button', async () => {
    open('/stok/kategoriler', 'DEPO_SORUMLUSU', {
      'GET /api/v1/categories': apiError(500, 'INTERNAL_ERROR', 'Beklenmeyen bir hata oluştu.'),
    })

    expect(await screen.findByText('Liste yüklenemedi', undefined, PAGE_LOAD)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Tekrar Dene' })).toBeInTheDocument()
  })
})
