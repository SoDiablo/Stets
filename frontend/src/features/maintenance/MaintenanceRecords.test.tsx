import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { formatDate } from '../../shared/format'
import { apiError, mockApi, type ApiCall, type RouteHandler } from '../../test/api-mock'
import { todayIso } from './record-schema'

type Role = 'YONETICI' | 'DEPO_SORUMLUSU' | 'TEKNIK_PERSONEL'

const PAGE_LOAD = { timeout: 5000 }
const ROLE_IDS: Record<Role, number> = { YONETICI: 1, DEPO_SORUMLUSU: 2, TEKNIK_PERSONEL: 3 }

const FACILITIES = {
  items: [
    {
      facility_id: 1,
      name: 'Saha 1',
      facility_type: 'Futbol Sahası',
      surface_type: 'Doğal Çim',
      location: null,
      capacity: 22,
      status: 'ACIK',
      area_type: 'HALI_SAHA',
    },
    {
      facility_id: 3,
      name: 'Spor Salonu',
      facility_type: 'Kapalı Salon',
      surface_type: 'Parke',
      location: null,
      capacity: 30,
      status: 'ACIK',
      area_type: 'BASKETBOL',
    },
  ],
  total: 2,
  page: 1,
  page_size: 100,
}

const PLAN = {
  plan_id: 11,
  facility_id: 1,
  facility_name: 'Saha 1',
  maintenance_type: 'GUBRELEME',
  period_days: 21,
  last_date: '2026-10-04',
  next_date: '2026-10-25',
  is_active: true,
  due_state: 'BAKIM_GECIKTI',
}
const PLANS = { items: [PLAN], total: 1, page: 1, page_size: 20 }

const RECORDS = {
  items: [
    {
      record_id: 31,
      plan_id: null,
      facility_id: null,
      facility_name: null,
      equipment_id: 9,
      equipment_name: 'Çim Biçme Motoru',
      serial_no: 'CBM-0092',
      maintenance_type: 'Onarım',
      maintenance_date: '2026-12-04',
      materials_used: 'Bıçak seti, yağ',
      duration_min: 90,
      notes: null,
      performed_by: 3,
      performed_by_name: 'Selin Öztürk',
    },
    {
      record_id: 30,
      plan_id: 11,
      facility_id: 1,
      facility_name: 'Saha 1',
      equipment_id: null,
      equipment_name: null,
      serial_no: null,
      maintenance_type: 'BICME',
      maintenance_date: '2026-12-02',
      materials_used: null,
      duration_min: 120,
      notes: 'Kale önleri dahil',
      performed_by: 3,
      performed_by_name: 'Selin Öztürk',
    },
  ],
  total: 2,
  page: 1,
  page_size: 20,
}

function open(role: Role, path: string, routes: Record<string, unknown> = {}) {
  const api = mockApi({
    'GET /api/v1/auth/me': {
      user_id: 3,
      full_name: 'Selin Öztürk',
      email: 'teknik@stets.local',
      role: { role_id: ROLE_IDS[role], role_name: role },
    },
    'GET /api/v1/facilities': FACILITIES,
    'GET /api/v1/maintenance-plans': PLANS,
    'GET /api/v1/maintenance-records': RECORDS,
    ...(routes as Record<string, RouteHandler>),
  })
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', path)
  render(<App />)
  return api
}

async function recordsTab() {
  await screen.findByRole('heading', { level: 1, name: 'Bakım & Onarım' }, PAGE_LOAD)
  await userEvent.click(screen.getByRole('tab', { name: 'Bakım Kayıtları' }))
  return screen.findByRole('table', { name: 'Bakım kayıtları' })
}

async function openRecordModal() {
  await screen.findByRole('heading', { level: 1, name: 'Bakım & Onarım' }, PAGE_LOAD)
  await userEvent.click(screen.getByRole('button', { name: 'Bakım Kaydı Ekle' }))
  return screen.findByRole('dialog', { name: 'Bakım Kaydı Ekle' })
}

const lastCall = (api: { calls: ApiCall[] }, path: string) =>
  api.calls.filter((call) => call.path === path).at(-1)

describe('Bakım & Onarım → Bakım Kayıtları (FR-29, FR-31, FR-32)', () => {
  it('lists facility and serial-numbered equipment records, newest first', async () => {
    open('YONETICI', '/bakim')

    const table = await recordsTab()
    const rows = within(table).getAllByRole('row').slice(1)
    expect(within(rows[0]).getByText('04.12.2026')).toBeInTheDocument()
    expect(within(rows[0]).getByText('Çim Biçme Motoru')).toBeInTheDocument()
    expect(within(rows[0]).getByText('Seri No: CBM-0092 · ekipman')).toBeInTheDocument()
    expect(within(rows[0]).getByText('Onarım')).toBeInTheDocument()
    expect(within(rows[0]).getByText('Bıçak seti, yağ')).toBeInTheDocument()
    expect(within(rows[0]).getByText('90 dk')).toBeInTheDocument()
    expect(within(rows[1]).getByText('Saha 1')).toBeInTheDocument()
    expect(within(rows[1]).getByText('Biçme')).toBeInTheDocument() // code shown as its label
    expect(within(rows[1]).getByText('Kale önleri dahil')).toBeInTheDocument()
    expect(within(rows[1]).getByText('Selin Öztürk')).toBeInTheDocument()
    // The Yönetici reads only; records have no edit or delete action (BR-15).
    expect(screen.queryByRole('button', { name: 'Bakım Kaydı Ekle' })).not.toBeInTheDocument()
    expect(within(table).queryByRole('button')).not.toBeInTheDocument()
  })

  it('filters by facility, date range and type (FR-31)', async () => {
    const api = open('YONETICI', '/bakim')
    await recordsTab()

    await userEvent.selectOptions(screen.getByLabelText('Saha'), '1')
    await userEvent.type(screen.getByLabelText('Başlangıç tarihi'), '01.11.2026')
    await userEvent.type(screen.getByLabelText('Bitiş tarihi'), '30.11.2026')
    await userEvent.selectOptions(screen.getByLabelText('İşlem türü'), 'BICME')

    await waitFor(() => {
      const call = lastCall(api, '/api/v1/maintenance-records')
      expect(call?.query.get('facility_id')).toBe('1')
      expect(call?.query.get('date_from')).toBe('2026-11-01')
      expect(call?.query.get('date_to')).toBe('2026-11-30')
      expect(call?.query.get('maintenance_type')).toBe('BICME')
    })
  })

  it('Teknik Personel records maintenance of a plan; the toast gives the new next date', async () => {
    const api = open('TEKNIK_PERSONEL', '/bakim', {
      'POST /api/v1/maintenance-records': ({ body }: ApiCall) => ({
        record: { ...RECORDS.items[1], ...(body as object), record_id: 40 },
        plan: { ...PLAN, last_date: '2026-10-25', next_date: '2026-11-15' },
      }),
    })

    const dialog = await openRecordModal()
    await waitFor(() =>
      expect(within(dialog).getByRole('option', { name: 'Saha 1' })).toBeInTheDocument(),
    )
    await userEvent.selectOptions(within(dialog).getByLabelText('Saha'), '1')
    const planSelect = await within(dialog).findByLabelText('Bakım planı')
    await waitFor(() =>
      expect(
        within(planSelect).getByRole('option', { name: 'Gübreleme — sonraki 25.10.2026' }),
      ).toBeInTheDocument(),
    )
    await userEvent.selectOptions(planSelect, '11')
    // The plan brings its type.
    await waitFor(() => expect(within(dialog).getByLabelText('İşlem')).toHaveValue('GUBRELEME'))
    expect(within(dialog).getByLabelText('Bakım tarihi')).toHaveValue(formatDate(todayIso()))
    await userEvent.type(within(dialog).getByLabelText('Kullanılan malzeme'), 'NPK 50 kg')
    await userEvent.type(within(dialog).getByLabelText('Süre (dakika)'), '45')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Kaydı Ekle' }))

    expect(
      await screen.findByText('Bakım kaydedildi. Sonraki bakım: 15.11.2026.'),
    ).toBeInTheDocument()
    expect(lastCall(api, '/api/v1/maintenance-records')?.method).toBe('POST')
    expect(api.calls.find((call) => call.method === 'POST')?.body).toEqual({
      facility_id: 1,
      plan_id: 11,
      maintenance_type: 'GUBRELEME',
      maintenance_date: todayIso(),
      materials_used: 'NPK 50 kg',
      duration_min: 45,
    })
  })

  it('a future date is refused before sending (BR-13)', async () => {
    const api = open('TEKNIK_PERSONEL', '/bakim')
    const dialog = await openRecordModal()
    await waitFor(() =>
      expect(within(dialog).getByRole('option', { name: 'Saha 1' })).toBeInTheDocument(),
    )
    await userEvent.selectOptions(within(dialog).getByLabelText('Saha'), '1')
    await userEvent.selectOptions(within(dialog).getByLabelText('İşlem'), 'BICME')
    const date = within(dialog).getByLabelText('Bakım tarihi')
    await userEvent.clear(date)
    await userEvent.type(date, '01.01.2999')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Kaydı Ekle' }))

    expect(await within(dialog).findByText('Bakım tarihi gelecekte olamaz.')).toBeInTheDocument()
    expect(api.calls.some((call) => call.method === 'POST')).toBe(false)
  })

  it('a serial-numbered unit can be the target instead of a facility (FR-32)', async () => {
    const api = open('TEKNIK_PERSONEL', '/bakim', {
      'GET /api/v1/equipment': {
        items: [{ equipment_id: 9, name: 'Çim Biçme Motoru', serial_no: 'CBM-0092' }],
        total: 1,
        page: 1,
        page_size: 100,
      },
      'POST /api/v1/maintenance-records': ({ body }: ApiCall) => ({
        record: { ...RECORDS.items[0], ...(body as object), record_id: 41 },
        plan: null,
      }),
    })
    const dialog = await openRecordModal()

    await userEvent.selectOptions(within(dialog).getByLabelText('Kayıt hedefi'), 'equipment')
    const unit = within(dialog).getByLabelText('Ekipman')
    await waitFor(() => expect(unit).toBeEnabled())
    await userEvent.selectOptions(unit, '9')
    await userEvent.selectOptions(within(dialog).getByLabelText('İşlem'), 'DIGER')
    await userEvent.type(within(dialog).getByLabelText('İşlem adı'), 'Onarım')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Kaydı Ekle' }))

    expect(await screen.findByText('Bakım kaydedildi.')).toBeInTheDocument()
    const units = lastCall(api, '/api/v1/equipment')
    expect(units?.query.get('track_type')).toBe('SERINO')
    expect(api.calls.find((call) => call.method === 'POST')?.body).toEqual({
      equipment_id: 9,
      maintenance_type: 'Onarım',
      maintenance_date: todayIso(),
    })
  })

  it('says so when the equipment list cannot be loaded', async () => {
    open('TEKNIK_PERSONEL', '/bakim', {
      'GET /api/v1/equipment': apiError(404, 'NOT_FOUND', 'Kayıt bulunamadı.'),
    })
    const dialog = await openRecordModal()

    await userEvent.selectOptions(within(dialog).getByLabelText('Kayıt hedefi'), 'equipment')

    expect(
      await within(dialog).findByText('Ekipman listesi şu anda alınamıyor.'),
    ).toBeInTheDocument()
    expect(within(dialog).getByLabelText('Ekipman')).toBeDisabled()
  })

  it('"Kaydet" on a plan row opens the record form for that plan', async () => {
    const api = open('TEKNIK_PERSONEL', '/bakim', {
      'POST /api/v1/maintenance-records': {
        record: { ...RECORDS.items[1], record_id: 42 },
        plan: { ...PLAN, next_date: '2027-01-02' },
      },
    })
    await screen.findByRole('table', { name: 'Bakım planları' }, PAGE_LOAD)

    await userEvent.click(screen.getByRole('button', { name: 'Saha 1 Gübreleme: bakım kaydet' }))
    const dialog = await screen.findByRole('dialog', { name: 'Bakım Kaydı Ekle' })
    expect(dialog).toHaveTextContent('Saha: Saha 1 — plan: Gübreleme')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Kaydı Ekle' }))

    expect(
      await screen.findByText('Bakım kaydedildi. Sonraki bakım: 02.01.2027.'),
    ).toBeInTheDocument()
    expect(api.calls.find((call) => call.method === 'POST')?.body).toMatchObject({
      plan_id: 11,
      facility_id: 1,
      maintenance_type: 'GUBRELEME',
    })
  })

  it('a server field message appears next to the field', async () => {
    open('TEKNIK_PERSONEL', '/bakim', {
      'POST /api/v1/maintenance-records': apiError(400, 'VALIDATION_ERROR', 'Geçersiz.', {
        details: { fields: { maintenance_date: 'Bakım tarihi gelecekte olamaz.' } },
      }),
    })
    const dialog = await openRecordModal()
    await waitFor(() =>
      expect(within(dialog).getByRole('option', { name: 'Saha 1' })).toBeInTheDocument(),
    )
    await userEvent.selectOptions(within(dialog).getByLabelText('Saha'), '1')
    await userEvent.selectOptions(within(dialog).getByLabelText('İşlem'), 'SULAMA')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Kaydı Ekle' }))

    expect(await within(dialog).findByText('Bakım tarihi gelecekte olamaz.')).toBeInTheDocument()
  })
})

describe('Saha Detay → Bakım Geçmişi (FR-31)', () => {
  const DETAIL = {
    facility_id: 1,
    name: 'Saha 1',
    facility_type: 'Futbol Sahası',
    surface_type: 'Doğal Çim',
    location: null,
    capacity: 22,
    status: 'ACIK',
    last_maintenance_date: '2026-12-02',
    next_maintenance_date: '2026-12-09',
    open_fault_count: 0,
    // P3-Hi1 (#130) detail fields.
    area_type: 'HALI_SAHA',
    parent_facility_id: null,
    qr_enabled: false,
    opens_at: '08:00:00',
    closes_at: '23:00:00',
    parent_facility_name: null,
    support_areas: [],
  }

  it('every role reads the facility history (Depo Sorumlusu too), without an add button', async () => {
    const api = open('DEPO_SORUMLUSU', '/sahalar/1', {
      'GET /api/v1/facilities/:id': DETAIL,
      'GET /api/v1/maintenance-records': { ...RECORDS, items: [RECORDS.items[1]], total: 1 },
    })
    await screen.findByRole('heading', { level: 1, name: 'Saha 1' }, PAGE_LOAD)

    await userEvent.click(screen.getByRole('tab', { name: 'Bakım Geçmişi' }))

    const table = await screen.findByRole('table', { name: 'Bakım kayıtları' })
    expect(within(table).getByText('Kale önleri dahil')).toBeInTheDocument()
    expect(within(table).queryByText('Saha / Ekipman')).not.toBeInTheDocument()
    expect(lastCall(api, '/api/v1/maintenance-records')?.query.get('facility_id')).toBe('1')
    expect(screen.queryByRole('button', { name: 'Bakım Kaydı Ekle' })).not.toBeInTheDocument()
  })

  it('Teknik Personel adds a record for this facility', async () => {
    const api = open('TEKNIK_PERSONEL', '/sahalar/1', {
      'GET /api/v1/facilities/:id': DETAIL,
      'POST /api/v1/maintenance-records': { record: RECORDS.items[1], plan: null },
    })
    await screen.findByRole('heading', { level: 1, name: 'Saha 1' }, PAGE_LOAD)
    await userEvent.click(screen.getByRole('tab', { name: 'Bakım Geçmişi' }))

    await userEvent.click(screen.getByRole('button', { name: 'Bakım Kaydı Ekle' }))
    const dialog = await screen.findByRole('dialog', { name: 'Bakım Kaydı Ekle' })
    expect(dialog).toHaveTextContent('Saha: Saha 1')
    expect(within(dialog).queryByLabelText('Kayıt hedefi')).not.toBeInTheDocument()
    await userEvent.selectOptions(within(dialog).getByLabelText('İşlem'), 'SULAMA')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Kaydı Ekle' }))

    expect(await screen.findByText('Bakım kaydedildi.')).toBeInTheDocument()
    expect(api.calls.find((call) => call.method === 'POST')?.body).toEqual({
      facility_id: 1,
      maintenance_type: 'SULAMA',
      maintenance_date: todayIso(),
    })
  })
})

describe('todayIso', () => {
  it('uses the Istanbul calendar day', () => {
    // 22:30 UTC on 31.12 is already 01.01 in Istanbul (UTC+3).
    expect(todayIso(new Date('2026-12-31T22:30:00Z'))).toBe('2027-01-01')
    expect(todayIso(new Date('2026-12-31T20:30:00Z'))).toBe('2026-12-31')
  })
})
