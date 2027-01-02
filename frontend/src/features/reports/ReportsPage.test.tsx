import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { App } from '../../app/App'
import { apiError, mockApi, type MockedApi } from '../../test/api-mock'

type Role = 'YONETICI' | 'DEPO_SORUMLUSU' | 'TEKNIK_PERSONEL'

const PAGE_LOAD = { timeout: 5000 }
const ROLE_IDS: Record<Role, number> = { YONETICI: 1, DEPO_SORUMLUSU: 2, TEKNIK_PERSONEL: 3 }

const page = <T,>(items: T[]) => ({ items, total: items.length, page: 1, page_size: 20 })

const CATEGORIES = [
  { category_id: 1, category_name: 'Top', description: null },
  { category_id: 2, category_name: 'Krampon', description: null },
]
const BALL = {
  equipment_id: 9,
  name: 'Futbol Topu',
  category: { category_id: 1, category_name: 'Top' },
  track_type: 'SAYIMLI',
  serial_no: null,
  unit: 'adet',
  stock_qty: 3,
  min_stock: 5,
  faulty_qty: 1,
  stock_state: 'DUSUK',
  status: 'AKTIF',
  has_open_low_stock_alert: true,
}
const BOOT = {
  ...BALL,
  equipment_id: 4,
  name: 'Krampon 42',
  category: { category_id: 2, category_name: 'Krampon' },
  stock_qty: 6,
  min_stock: 2,
  faulty_qty: 0,
  stock_state: 'YETERLI',
  has_open_low_stock_alert: false,
}
const MOVEMENT = {
  movement_id: 31,
  equipment_id: 9,
  equipment_name: 'Futbol Topu',
  unit: 'adet',
  movement_type: 'GIRIS',
  direction: null,
  quantity: 10,
  movement_date: '2026-12-10T09:00:00Z',
  user_id: 2,
  user_name: 'Ahmet Demir',
  note: 'Yeni sezon alımı',
  assignment_id: null,
  fault_id: null,
}
const ASSIGNMENT = {
  assignment_id: 12,
  person: { person_id: 5, full_name: 'Can Kaya' },
  equipment: { equipment_id: 9, name: 'Futbol Topu', serial_no: null },
  issued_by: { user_id: 2, full_name: 'Ahmet Demir' },
  quantity: 2,
  returned_qty: 0,
  open_qty: 2,
  issue_date: '2026-12-08',
  due_date: '2026-12-20',
  return_date: null,
  return_condition: null,
  status: 'ACIK',
  is_overdue: false,
}
const PERSON = {
  person_id: 5,
  full_name: 'Can Kaya',
  person_type: 'SPORCU',
  team_unit: 'U19',
  phone: null,
  is_active: true,
}
const RECORD = {
  record_id: 3,
  plan_id: 1,
  facility_id: 2,
  facility_name: 'Saha 2',
  equipment_id: null,
  equipment_name: null,
  serial_no: null,
  maintenance_type: 'BICME',
  maintenance_date: '2026-12-09',
  materials_used: null,
  duration_min: 45,
  notes: 'Çim 3 cm',
  performed_by: 3,
  performed_by_name: 'Zeynep Arslan',
}
const FACILITY = {
  facility_id: 2,
  name: 'Saha 2',
  facility_type: 'Futbol Sahası',
  surface_type: 'Hibrit Çim',
  location: null,
  capacity: 22,
  status: 'ACIK',
  area_type: 'HALI_SAHA',
}
const CHANGING_ROOM = {
  ...FACILITY,
  facility_id: 8,
  name: 'Soyunma Odası 1',
  area_type: 'SOYUNMA_ODASI',
}
const RESERVATION = {
  reservation_id: 7,
  facility_name: 'Saha 2',
  member_name: 'Elif Şahin',
  starts_at: '2027-01-05T15:00:00Z',
  ends_at: '2027-01-05T16:00:00Z',
  status: 'GELMEDI',
}
const PACKAGE = {
  subscription_id: 4,
  member_name: 'Elif Şahin',
  subscription_type: 'PAKET',
  facility_name: null,
  starts_on: '2027-01-01',
  ends_on: '2027-01-31',
  remaining_hours: 3,
  state: 'EK_SURE',
  payment_status: 'ODEME_BEKLENIYOR',
}

const pdfFile = (name: string) =>
  new Response('%PDF-1.4', {
    headers: {
      'Content-Type': 'application/pdf',
      'Content-Disposition': `attachment; filename="${name}"`,
    },
  })

function openReports(role: Role, routes: Parameters<typeof mockApi>[0] = {}): MockedApi {
  const api = mockApi({
    'GET /api/v1/auth/me': {
      user_id: 3,
      full_name: 'Selin Öztürk',
      email: 'kullanici@stets.local',
      role: { role_id: ROLE_IDS[role], role_name: role },
      is_active: true,
    },
    'GET /api/v1/categories': CATEGORIES,
    'GET /api/v1/equipment': page([BALL, BOOT]),
    'GET /api/v1/stock-movements': page([MOVEMENT]),
    'GET /api/v1/assignments': page([ASSIGNMENT]),
    'GET /api/v1/persons': page([PERSON]),
    'GET /api/v1/maintenance-records': page([RECORD]),
    'GET /api/v1/facilities': page([FACILITY, CHANGING_ROOM]),
    'GET /api/v1/reports/reservations': page([RESERVATION]),
    'GET /api/v1/reports/subscriptions': page([PACKAGE]),
    'GET /api/v1/reports/collections': page([
      {
        month: '2027-01-01',
        cash: '60.00',
        card: '200.00',
        transfer: '50.00',
        collected: '310.00',
        outstanding: '740.00',
      },
    ]),
    'GET /api/v1/reports/:type/export': ({ params, query }) =>
      pdfFile(`${params.type}-2026-12-15.${query.get('format')}`),
    ...routes,
  })
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', '/raporlar')
  render(<App />)
  return api
}

const lastQuery = (api: MockedApi, path: string) =>
  api.calls.filter((call) => call.path === `/api/v1${path}`).at(-1)?.query

async function openTab(name: string) {
  await userEvent.click(await screen.findByRole('tab', { name }, PAGE_LOAD))
}

function tabNames() {
  return screen.getAllByRole('tab').map((tab) => tab.textContent)
}

function expectReadOnly(api: MockedApi) {
  expect(api.calls.filter((call) => call.method !== 'GET')).toEqual([])
}

afterEach(() => vi.restoreAllMocks())

describe('Raporlar (9.7) — tabs and roles (UI-4)', () => {
  it('Yonetici sees every tab, the downloads and Yazdır', async () => {
    openReports('YONETICI')
    await screen.findByRole('heading', { level: 1, name: 'Raporlar' }, PAGE_LOAD)

    await screen.findByRole('tablist', { name: 'Rapor türleri' })
    expect(tabNames()).toEqual([
      'Stok Durumu',
      'Stok Hareketleri',
      'Zimmetler',
      'Bakım',
      'Randevular',
      'Abonelikler',
      'Tahsilat',
    ])
    expect(screen.queryByText(/sonraki sürümde/)).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'PDF indir' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Excel indir' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Yazdır' })).toBeInTheDocument()
    expect(screen.queryByText('Bu ekran hazırlanıyor')).not.toBeInTheDocument()
  })

  it('Depo Sorumlusu sees the stock and assignment tabs only', async () => {
    openReports('DEPO_SORUMLUSU')
    await screen.findByRole('tablist', { name: 'Rapor türleri' }, PAGE_LOAD)
    expect(tabNames()).toEqual(['Stok Durumu', 'Stok Hareketleri', 'Zimmetler'])
  })

  it('Teknik Personel sees the desk tabs and never loads stock data', async () => {
    const api = openReports('TEKNIK_PERSONEL')
    await screen.findByRole('table', { name: 'Bakım raporu' }, PAGE_LOAD)
    expect(tabNames()).toEqual(['Bakım', 'Randevular', 'Abonelikler', 'Tahsilat'])
    expect(api.calls.some((call) => call.path.endsWith('/equipment'))).toBe(false)
    expect(api.calls.some((call) => call.path.endsWith('/assignments'))).toBe(false)
  })

  it('Yazdır calls window.print()', async () => {
    const print = vi.spyOn(window, 'print').mockImplementation(() => {})
    openReports('YONETICI')
    await userEvent.click(await screen.findByRole('button', { name: 'Yazdır' }, PAGE_LOAD))
    expect(print).toHaveBeenCalledTimes(1)
  })
})

describe('Raporlar — Stok Durumu', () => {
  it('lists the products with stock, minimum stock and status', async () => {
    const api = openReports('YONETICI')
    const table = await screen.findByRole('table', { name: 'Stok durumu raporu' }, PAGE_LOAD)

    const headers = within(table)
      .getAllByRole('columnheader')
      .map((cell) => cell.textContent)
    expect(headers).toEqual([
      'Ürün',
      'Kategori',
      'Stok',
      'Min. stok',
      'Arızalı',
      'Stok durumu',
      'Durum',
    ])
    const row = within(table).getAllByRole('row')[1]
    expect(row).toHaveTextContent('Futbol Topu')
    expect(row).toHaveTextContent('3 adet')
    expect(row).toHaveTextContent('5 adet')
    expect(within(row).getByText('Aktif')).toBeInTheDocument()
    expectReadOnly(api)
  })

  it('sends the category and stock state filters', async () => {
    const api = openReports('YONETICI')
    await screen.findByRole('table', { name: 'Stok durumu raporu' }, PAGE_LOAD)
    const user = userEvent.setup()

    await user.selectOptions(screen.getByRole('combobox', { name: 'Kategori' }), 'Krampon')
    await waitFor(() => expect(lastQuery(api, '/equipment')?.get('category_id')).toBe('2'))
    await user.selectOptions(screen.getByRole('combobox', { name: 'Stok durumu' }), 'DUSUK')
    await waitFor(() => expect(lastQuery(api, '/equipment')?.get('stock_state')).toBe('DUSUK'))
  })
})

describe('Raporlar — Stok Hareketleri', () => {
  it('sends the date range, product and movement type', async () => {
    const api = openReports('YONETICI')
    await openTab('Stok Hareketleri')
    const table = await screen.findByRole('table', { name: 'Stok hareketleri raporu' })
    expect(within(table).getAllByRole('row')[1]).toHaveTextContent('+10 adet')

    fireEvent.change(screen.getByLabelText('Başlangıç tarihi'), {
      target: { value: '2026-12-01' },
    })
    fireEvent.change(screen.getByLabelText('Bitiş tarihi'), { target: { value: '2026-12-15' } })
    await waitFor(() => {
      const query = lastQuery(api, '/stock-movements')
      expect(query?.get('date_from')).toBe('2026-12-01')
      expect(query?.get('date_to')).toBe('2026-12-15')
    })
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Hareket türü' }), 'GIRIS')
    await waitFor(() =>
      expect(lastQuery(api, '/stock-movements')?.get('movement_type')).toBe('GIRIS'),
    )
    expectReadOnly(api)
  })

  it('the category narrows the product list and the API gets the product', async () => {
    const api = openReports('YONETICI')
    await openTab('Stok Hareketleri')
    await screen.findByRole('table', { name: 'Stok hareketleri raporu' })
    const user = userEvent.setup()

    await user.selectOptions(screen.getByRole('combobox', { name: 'Kategori' }), 'Krampon')
    expect(await screen.findByText(/Ürün seçin\./)).toBeInTheDocument()
    const product = screen.getByRole('combobox', { name: 'Ürün' })
    const options = within(product)
      .getAllByRole('option')
      .map((option) => option.textContent)
    expect(options).toEqual(['Ürün seçin', 'Krampon 42'])

    const before = api.calls.length
    await user.selectOptions(product, 'Krampon 42')
    await waitFor(() => expect(lastQuery(api, '/stock-movements')?.get('equipment_id')).toBe('4'))
    expect(api.calls.length).toBeGreaterThan(before)
  })

  it('a backwards date range shows a warning and sends no request', async () => {
    const api = openReports('YONETICI')
    await openTab('Stok Hareketleri')
    await screen.findByRole('table', { name: 'Stok hareketleri raporu' })
    const sent = api.calls.filter((call) => call.path.endsWith('/stock-movements')).length

    fireEvent.change(screen.getByLabelText('Bitiş tarihi'), { target: { value: '2026-12-01' } })
    await waitFor(() =>
      expect(lastQuery(api, '/stock-movements')?.get('date_to')).toBe('2026-12-01'),
    )
    const afterTo = api.calls.filter((call) => call.path.endsWith('/stock-movements')).length
    fireEvent.change(screen.getByLabelText('Başlangıç tarihi'), {
      target: { value: '2026-12-10' },
    })

    expect(await screen.findByText(/Tarih aralığı geçersiz/)).toBeInTheDocument()
    expect(api.calls.filter((call) => call.path.endsWith('/stock-movements'))).toHaveLength(afterTo)
    expect(afterTo).toBeGreaterThan(sent)
  })
})

describe('Raporlar — Zimmetler', () => {
  it('lists assignments and sends the date range, person and status', async () => {
    const api = openReports('DEPO_SORUMLUSU')
    await openTab('Zimmetler')
    const table = await screen.findByRole('table', { name: 'Zimmet raporu' })
    const row = within(table).getAllByRole('row')[1]
    expect(row).toHaveTextContent('Can Kaya')
    expect(row).toHaveTextContent('08.12.2026')
    expect(row).toHaveTextContent('20.12.2026')

    fireEvent.change(screen.getByLabelText('Başlangıç tarihi'), {
      target: { value: '2026-12-01' },
    })
    await waitFor(() => expect(lastQuery(api, '/assignments')?.get('date_from')).toBe('2026-12-01'))
    const user = userEvent.setup()
    await user.selectOptions(await screen.findByRole('combobox', { name: 'Kişi' }), 'Can Kaya')
    await waitFor(() => expect(lastQuery(api, '/assignments')?.get('person_id')).toBe('5'))
    await user.selectOptions(screen.getByRole('combobox', { name: 'Zimmet durumu' }), 'GECIKMIS')
    await waitFor(() => expect(lastQuery(api, '/assignments')?.get('status')).toBe('GECIKMIS'))
    expectReadOnly(api)
  })
})

describe('Raporlar — Bakım', () => {
  it('lists records and sends the date range and facility', async () => {
    const api = openReports('YONETICI')
    await openTab('Bakım')
    const table = await screen.findByRole('table', { name: 'Bakım raporu' })
    const row = within(table).getAllByRole('row')[1]
    expect(row).toHaveTextContent('Saha 2')
    expect(row).toHaveTextContent('45 dk')
    expect(row).toHaveTextContent('Zeynep Arslan')

    fireEvent.change(screen.getByLabelText('Bitiş tarihi'), { target: { value: '2026-12-15' } })
    await waitFor(() =>
      expect(lastQuery(api, '/maintenance-records')?.get('date_to')).toBe('2026-12-15'),
    )
    await userEvent.selectOptions(await screen.findByRole('combobox', { name: 'Saha' }), 'Saha 2')
    await waitFor(() =>
      expect(lastQuery(api, '/maintenance-records')?.get('facility_id')).toBe('2'),
    )
    expectReadOnly(api)
  })
})

describe('Raporlar — Randevular (P3-L5)', () => {
  it('lists reservations and sends the date range, area and status', async () => {
    const api = openReports('TEKNIK_PERSONEL')
    await openTab('Randevular')
    const table = await screen.findByRole('table', { name: 'Randevu raporu' })
    const row = within(table).getAllByRole('row')[1]
    expect(row).toHaveTextContent('Saha 2')
    expect(row).toHaveTextContent('Elif Şahin')
    expect(row).toHaveTextContent('05.01.2027 18:00–19:00')
    expect(within(row).getByText('Gelmedi')).toBeInTheDocument()

    const user = userEvent.setup()
    fireEvent.change(screen.getByLabelText('Başlangıç tarihi'), { target: { value: '2027-01-01' } })
    fireEvent.change(screen.getByLabelText('Bitiş tarihi'), { target: { value: '2027-01-31' } })
    const area = screen.getByRole('combobox', { name: 'Alan' })
    await user.selectOptions(area, await within(area).findByRole('option', { name: 'Saha 2' }))
    expect(within(area).queryByRole('option', { name: 'Soyunma Odası 1' })).not.toBeInTheDocument()
    await user.selectOptions(screen.getByRole('combobox', { name: 'Randevu durumu' }), 'Gelmedi')
    await waitFor(() =>
      expect(Object.fromEntries(lastQuery(api, '/reports/reservations') ?? [])).toMatchObject({
        date_from: '2027-01-01',
        date_to: '2027-01-31',
        facility_id: '2',
        status: 'GELMEDI',
      }),
    )
    expectReadOnly(api)
  })
})

describe('Raporlar — Abonelikler (P3-L5)', () => {
  it('lists subscriptions and sends the type, state, payment status and end dates', async () => {
    const api = openReports('YONETICI')
    await openTab('Abonelikler')
    const table = await screen.findByRole('table', { name: 'Abonelik raporu' })
    const row = within(table).getAllByRole('row')[1]
    for (const text of ['Elif Şahin', 'Paket', '01.01.2027 – 31.01.2027', '3', 'Ek sürede']) {
      expect(row).toHaveTextContent(text)
    }
    expect(row).toHaveTextContent('Ödeme bekleniyor')

    const user = userEvent.setup()
    for (const [name, option] of [
      ['Abonelik türü', 'Paket'],
      ['Abonelik durumu', 'Ek sürede'],
      ['Ödeme durumu', 'Ödeme bekleniyor'],
    ]) {
      await user.selectOptions(screen.getByRole('combobox', { name }), option)
    }
    fireEvent.change(screen.getByLabelText('Bitiş tarihi: en erken'), {
      target: { value: '2027-01-01' },
    })
    fireEvent.change(screen.getByLabelText('Bitiş tarihi: en geç'), {
      target: { value: '2027-01-31' },
    })
    const chosen = {
      ends_from: '2027-01-01',
      ends_to: '2027-01-31',
      subscription_type: 'PAKET',
      state: 'EK_SURE',
      payment_status: 'ODEME_BEKLENIYOR',
    }
    await waitFor(() =>
      expect(Object.fromEntries(lastQuery(api, '/reports/subscriptions') ?? [])).toMatchObject(
        chosen,
      ),
    )
    expectReadOnly(api)

    fireEvent.change(screen.getByLabelText('Bitiş tarihi: en erken'), {
      target: { value: '2027-02-01' },
    })
    expect(await screen.findByText(/Tarih aralığı geçersiz/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'PDF indir' })).toBeDisabled()
  })
})

describe('Raporlar — PDF / Excel (FR-41)', () => {
  function stubDownload() {
    const created = vi.fn((blob: Blob) => (blob ? 'blob:rapor' : ''))
    Object.assign(URL, { createObjectURL: created, revokeObjectURL: vi.fn() })
    const names: string[] = []
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      names.push(this.download)
    })
    return { created, names }
  }

  const exportCalls = (api: MockedApi) => api.calls.filter((call) => call.path.endsWith('/export'))

  it('PDF indir downloads the stock report with the current filters', async () => {
    const { created, names } = stubDownload()
    const api = openReports('YONETICI')
    await screen.findByRole('table', { name: 'Stok durumu raporu' }, PAGE_LOAD)
    const user = userEvent.setup()
    await user.selectOptions(screen.getByRole('combobox', { name: 'Kategori' }), 'Krampon')

    await user.click(screen.getByRole('button', { name: 'PDF indir' }))

    expect(await screen.findByText(/PDF dosyası indirildi/)).toHaveTextContent(
      'stock-status-2026-12-15.pdf',
    )
    const [call] = exportCalls(api)
    expect(call).toMatchObject({ method: 'GET', path: '/api/v1/reports/stock-status/export' })
    expect(call.query.get('format')).toBe('pdf')
    expect(call.query.get('category_id')).toBe('2')
    expect(call.query.has('page')).toBe(false)
    expect(created).toHaveBeenCalledTimes(1)
    expect(names).toEqual(['stock-status-2026-12-15.pdf'])
    expectReadOnly(api)
  })

  it('every tab exports its own report type and filters', async () => {
    stubDownload()
    const api = openReports('YONETICI')
    const user = userEvent.setup()

    await openTab('Zimmetler')
    await screen.findByRole('table', { name: 'Zimmet raporu' })
    await user.selectOptions(screen.getByRole('combobox', { name: 'Zimmet durumu' }), 'GECIKMIS')
    await user.click(screen.getByRole('button', { name: 'Excel indir' }))
    await screen.findByText(/Excel dosyası indirildi/)

    await openTab('Bakım')
    await screen.findByRole('table', { name: 'Bakım raporu' })
    fireEvent.change(screen.getByLabelText('Başlangıç tarihi'), {
      target: { value: '2026-12-01' },
    })
    await user.click(screen.getByRole('button', { name: 'PDF indir' }))
    await waitFor(() => expect(exportCalls(api)).toHaveLength(2))

    await openTab('Randevular')
    await screen.findByRole('table', { name: 'Randevu raporu' })
    await user.selectOptions(screen.getByRole('combobox', { name: 'Randevu durumu' }), 'GELMEDI')
    await user.click(screen.getByRole('button', { name: 'PDF indir' }))
    await waitFor(() => expect(exportCalls(api)).toHaveLength(3))

    await openTab('Abonelikler')
    await screen.findByRole('table', { name: 'Abonelik raporu' })
    await user.selectOptions(screen.getByRole('combobox', { name: 'Abonelik türü' }), 'PAKET')
    fireEvent.change(screen.getByLabelText('Bitiş tarihi: en geç'), {
      target: { value: '2027-01-31' },
    })
    await user.click(screen.getByRole('button', { name: 'Excel indir' }))
    await waitFor(() => expect(exportCalls(api)).toHaveLength(4))

    const [usage, maintenance, reservations, subscriptions] = exportCalls(api)
    expect(reservations.path).toBe('/api/v1/reports/reservations/export')
    expect(reservations.query.get('status')).toBe('GELMEDI')
    expect(reservations.query.has('page')).toBe(false)
    expect(subscriptions.path).toBe('/api/v1/reports/subscriptions/export')
    expect(subscriptions.query.get('subscription_type')).toBe('PAKET')
    expect(subscriptions.query.get('ends_to')).toBe('2027-01-31')
    expect(usage.path).toBe('/api/v1/reports/equipment-usage/export')
    expect(usage.query.get('format')).toBe('xlsx')
    expect(usage.query.get('status')).toBe('GECIKMIS')
    expect(maintenance.path).toBe('/api/v1/reports/maintenance/export')
    expect(maintenance.query.get('date_from')).toBe('2026-12-01')
  })

  it('a failed download shows the error and saves nothing', async () => {
    const { created } = stubDownload()
    openReports('DEPO_SORUMLUSU', {
      'GET /api/v1/reports/:type/export': apiError(403, 'FORBIDDEN', 'Bu işlem için yetkiniz yok.'),
    })
    await screen.findByRole('table', { name: 'Stok durumu raporu' }, PAGE_LOAD)

    await userEvent.click(screen.getByRole('button', { name: 'Excel indir' }))

    expect(await screen.findByText('Bu işlem için yetkiniz yok.')).toBeInTheDocument()
    expect(created).not.toHaveBeenCalled()
  })

  it('the downloads wait while the filters cannot run', async () => {
    openReports('YONETICI')
    await openTab('Stok Hareketleri')
    await screen.findByRole('table', { name: 'Stok hareketleri raporu' })

    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Kategori' }), 'Krampon')
    expect(screen.getByRole('button', { name: 'PDF indir' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Excel indir' })).toBeDisabled()
  })
})

describe('Raporlar — Tahsilat (#182)', () => {
  it('shows one row per month with the methods, the total and the debt', async () => {
    const api = openReports('TEKNIK_PERSONEL')
    await openTab('Tahsilat')
    const table = await screen.findByRole('table', { name: 'Aylık tahsilat raporu' })
    const row = within(table).getAllByRole('row')[1]
    expect(row).toHaveTextContent('Ocak 2027')
    for (const text of ['60,00 TL', '200,00 TL', '50,00 TL', '310,00 TL', '740,00 TL']) {
      expect(row).toHaveTextContent(text)
    }
    expectReadOnly(api)
  })
})
