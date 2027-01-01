import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { apiError, mockApi, type ApiCall, type RouteHandler } from '../../test/api-mock'

type Role = 'YONETICI' | 'DEPO_SORUMLUSU' | 'TEKNIK_PERSONEL'

const PAGE_LOAD = { timeout: 5000 }
const ROLE_IDS: Record<Role, number> = { YONETICI: 1, DEPO_SORUMLUSU: 2, TEKNIK_PERSONEL: 3 }

const FACILITIES = {
  items: [
    {
      facility_id: 2,
      name: 'Saha 2',
      facility_type: 'Futbol Sahası',
      surface_type: 'Hibrit Çim',
      location: null,
      capacity: 22,
      status: 'ACIK',
      area_type: 'HALI_SAHA',
      parent_facility_id: null,
      qr_enabled: false,
    },
    {
      facility_id: 5,
      name: 'Soyunma Odası A',
      facility_type: 'Soyunma Odası',
      surface_type: null,
      location: null,
      capacity: null,
      status: 'ACIK',
      area_type: 'SOYUNMA_ODASI',
      parent_facility_id: 2,
      qr_enabled: false,
    },
  ],
  total: 2,
  page: 1,
  page_size: 100,
}
const EQUIPMENT = {
  items: [{ equipment_id: 9, name: 'Futbol Topu', serial_no: null, stock_qty: 10 }],
  total: 1,
  page: 1,
  page_size: 100,
}

const FAULT = {
  fault_id: 7,
  target: 'SAHA',
  equipment_id: null,
  equipment_name: null,
  serial_no: null,
  facility_id: 2,
  facility_name: 'Saha 2',
  description: 'Çimlerde yıpranma var.',
  severity: 'YUKSEK',
  affected_qty: null,
  status: 'ACIK',
  reported_by: 2,
  reported_by_name: 'Ali Veli',
  reported_at: '2026-12-12T07:30:00Z',
  resolved_at: null,
  resolution_note: null,
  scrap_requested_at: null,
}
const EQUIPMENT_FAULT = {
  ...FAULT,
  fault_id: 8,
  target: 'EKIPMAN',
  equipment_id: 9,
  equipment_name: 'Futbol Topu',
  facility_id: null,
  facility_name: null,
  description: 'Patlak',
  severity: 'ORTA',
  affected_qty: 3,
  status: 'ONARIMDA',
}
const LIST = { items: [FAULT, EQUIPMENT_FAULT], total: 2, page: 1, page_size: 20 }

function openFaults(role: Role, routes: Record<string, unknown> = {}) {
  const api = mockApi({
    'GET /api/v1/auth/me': {
      user_id: 3,
      full_name: 'Selin Öztürk',
      email: 'kullanici@stets.local',
      role: { role_id: ROLE_IDS[role], role_name: role },
    },
    'GET /api/v1/facilities': FACILITIES,
    'GET /api/v1/equipment': EQUIPMENT,
    'GET /api/v1/faults': LIST,
    'GET /api/v1/faults/scrap-requests': [],
    'GET /api/v1/faults/unusable-equipment': {
      items: [
        {
          equipment_id: 9,
          name: 'Futbol Topu',
          category: { category_id: 1, category_name: 'Toplar' },
          serial_no: null,
          track_type: 'SAYIMLI',
          status: 'AKTIF',
          stock_qty: 7,
          faulty_qty: 3,
          open_fault_count: 1,
          reason: 'arizali',
          fault_ids: [8],
          reported_at: '2026-12-14T10:00:00Z',
        },
      ],
      total: 1,
      page: 1,
      page_size: 20,
    },
    'GET /api/v1/faults/:id': ({ params }: ApiCall) =>
      [FAULT, EQUIPMENT_FAULT].find((item) => item.fault_id === Number(params.id)),
    ...(routes as Record<string, RouteHandler>),
  })
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', '/arizalar')
  render(<App />)
  return api
}

async function faultTable() {
  await screen.findByRole('heading', { level: 1, name: 'Arıza Takibi' }, PAGE_LOAD)
  return screen.findByRole('table', { name: 'Arıza listesi' })
}

describe('Arıza Takibi (9.6) — list', () => {
  it('lists unusable equipment with its Turkish reason', async () => {
    openFaults('DEPO_SORUMLUSU')
    expect(
      await screen.findByRole('table', { name: 'Kullanılamaz ekipman listesi' }),
    ).toBeInTheDocument()
    expect(screen.getAllByText('Arızalı').length).toBeGreaterThan(0)
  })

  it('lists date, target, status and priority', async () => {
    openFaults('DEPO_SORUMLUSU')

    const table = await faultTable()
    const rows = within(table).getAllByRole('row').slice(1)
    expect(within(rows[0]).getByText('12.12.2026 10:30')).toBeInTheDocument()
    expect(within(rows[0]).getByText('Saha 2')).toBeInTheDocument()
    expect(within(rows[0]).getByText('Açık')).toBeInTheDocument()
    expect(within(rows[0]).getByText('Yüksek')).toBeInTheDocument()
    expect(within(rows[1]).getByText('Futbol Topu')).toBeInTheDocument()
    expect(within(rows[1]).getByText('ekipman · 3 adet')).toBeInTheDocument()
    expect(within(rows[1]).getByText('Onarımda')).toBeInTheDocument()
  })

  it('filters by status', async () => {
    const api = openFaults('YONETICI')
    await faultTable()

    await userEvent.selectOptions(screen.getByLabelText('Durum'), 'ONARIMDA')

    await waitFor(() =>
      expect(
        api.calls
          .filter((call) => call.path === '/api/v1/faults')
          .at(-1)
          ?.query.get('status'),
      ).toBe('ONARIMDA'),
    )
  })
})

describe('Arıza Takibi (9.6) — report (FR-33)', () => {
  it('every role reports a facility fault; the toast gives the fault number', async () => {
    const api = openFaults('DEPO_SORUMLUSU', {
      'POST /api/v1/faults': ({ body }: ApiCall) => ({
        ...FAULT,
        ...(body as object),
        fault_id: 12,
      }),
    })
    await faultTable()

    await userEvent.selectOptions(screen.getByLabelText('Ekipman / Saha seçin'), 'SAHA:2')
    expect(screen.getByLabelText('Etkilenen miktar')).toBeDisabled()
    await userEvent.type(screen.getByLabelText('Arıza açıklaması'), 'Kale direği kırık')
    await userEvent.selectOptions(screen.getByLabelText('Öncelik'), 'YUKSEK')
    await userEvent.click(screen.getByRole('button', { name: 'Arıza Bildir' }))

    expect(await screen.findByText('Arıza bildirildi. Arıza no: 12.')).toBeInTheDocument()
    expect(api.calls.find((call) => call.method === 'POST')?.body).toEqual({
      facility_id: 2,
      description: 'Kale direği kırık',
      severity: 'YUKSEK',
    })
  })

  it('an equipment fault needs the affected quantity (target exclusive)', async () => {
    const api = openFaults('TEKNIK_PERSONEL', {
      'POST /api/v1/faults': ({ body }: ApiCall) => ({
        ...EQUIPMENT_FAULT,
        ...(body as object),
        fault_id: 13,
        status: 'ACIK',
      }),
    })
    await faultTable()
    await waitFor(() =>
      expect(screen.getByRole('option', { name: 'Futbol Topu' })).toBeInTheDocument(),
    )

    await userEvent.selectOptions(screen.getByLabelText('Ekipman / Saha seçin'), 'EKIPMAN:9')
    await userEvent.type(screen.getByLabelText('Arıza açıklaması'), 'Patlak')
    await userEvent.click(screen.getByRole('button', { name: 'Arıza Bildir' }))
    expect(
      await screen.findByText('Ekipman arızasında etkilenen miktar zorunludur (en az 1).'),
    ).toBeInTheDocument()
    expect(api.calls.some((call) => call.method === 'POST')).toBe(false)

    await userEvent.type(screen.getByLabelText('Etkilenen miktar'), '3')
    await userEvent.click(screen.getByRole('button', { name: 'Arıza Bildir' }))

    expect(await screen.findByText('Arıza bildirildi. Arıza no: 13.')).toBeInTheDocument()
    expect(api.calls.find((call) => call.method === 'POST')?.body).toEqual({
      equipment_id: 9,
      affected_qty: 3,
      description: 'Patlak',
      severity: 'ORTA',
    })
  })

  it('a BR-01 refusal (not enough usable stock) is shown at the top of the form', async () => {
    openFaults('TEKNIK_PERSONEL', {
      'POST /api/v1/faults': apiError(409, 'BUSINESS_RULE', 'Stok miktarı negatif olamaz.', {
        rule: 'BR-01',
      }),
    })
    await faultTable()
    await waitFor(() =>
      expect(screen.getByRole('option', { name: 'Futbol Topu' })).toBeInTheDocument(),
    )

    await userEvent.selectOptions(screen.getByLabelText('Ekipman / Saha seçin'), 'EKIPMAN:9')
    await userEvent.type(screen.getByLabelText('Arıza açıklaması'), 'Patlak')
    await userEvent.type(screen.getByLabelText('Etkilenen miktar'), '30')
    await userEvent.click(screen.getByRole('button', { name: 'Arıza Bildir' }))

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Arıza bildirilemedi.')
    expect(alert).toHaveTextContent('Stok miktarı negatif olamaz.')
  })

  it('without the equipment list, facilities can still be chosen', async () => {
    openFaults('DEPO_SORUMLUSU', {
      'GET /api/v1/equipment': apiError(404, 'NOT_FOUND', 'Kayıt bulunamadı.'),
    })
    await faultTable()

    expect(
      await screen.findByText('Ekipman listesi şu anda alınamıyor; saha seçilebilir.'),
    ).toBeInTheDocument()
    expect(screen.getByRole('option', { name: 'Saha 2' })).toBeInTheDocument()
  })
})

describe('Arıza Takibi (9.6) — status flow (FR-34)', () => {
  it('Teknik Personel moves an open fault one step with a note', async () => {
    let status = 'ACIK'
    const api = openFaults('TEKNIK_PERSONEL', {
      'GET /api/v1/faults/:id': () => ({ ...FAULT, status }),
      'POST /api/v1/faults/:id/transitions': ({ body }: ApiCall) => {
        status = (body as { to_status: string }).to_status
        return { ...FAULT, status }
      },
    })
    await faultTable()

    await userEvent.click(screen.getByRole('button', { name: 'Arıza 7: detay' }))
    const dialog = await screen.findByRole('dialog', { name: 'Arıza 7' })
    expect(await within(dialog).findByText('Çimlerde yıpranma var.')).toBeInTheDocument()
    expect(within(dialog).getByText('Ali Veli')).toBeInTheDocument()
    expect(within(dialog).getByLabelText('Durum sırası')).toHaveTextContent(
      /Durum sırası:.*Açık.*İncelemede.*Onarımda.*Çözüldü/,
    )
    expect(
      within(dialog).getByLabelText('Durum sırası').querySelector('[aria-current="step"]'),
    ).toHaveTextContent('Açık')
    await userEvent.type(within(dialog).getByLabelText('Not'), 'Saha kontrol edildi')
    await userEvent.click(within(dialog).getByRole('button', { name: 'İncelemeye Al' }))

    expect(await screen.findByText('Arıza 7: İncelemede.')).toBeInTheDocument()
    const call = api.calls.find((item) => item.path === '/api/v1/faults/7/transitions')
    expect(call?.body).toEqual({ to_status: 'INCELEMEDE', note: 'Saha kontrol edildi' })
    // The next step is offered right away.
    expect(within(dialog).getByRole('button', { name: 'Onarıma Al' })).toBeInTheDocument()
    expect(
      within(dialog).getByLabelText('Durum sırası').querySelector('[aria-current="step"]'),
    ).toHaveTextContent('İncelemede')
  })

  it('an Onarımda fault offers "Çözüldü Olarak Kapat"', async () => {
    openFaults('TEKNIK_PERSONEL')
    await faultTable()

    await userEvent.click(screen.getByRole('button', { name: 'Arıza 8: detay' }))
    const dialog = await screen.findByRole('dialog', { name: 'Arıza 8' })

    expect(
      await within(dialog).findByRole('button', { name: 'Çözüldü Olarak Kapat' }),
    ).toBeInTheDocument()
  })

  it('closing a repaired equipment fault says the units are back in stock (FR-36)', async () => {
    let status = 'ONARIMDA'
    const api = openFaults('TEKNIK_PERSONEL', {
      'GET /api/v1/faults/:id': () => ({ ...EQUIPMENT_FAULT, status }),
      'POST /api/v1/faults/:id/transitions': ({ body }: ApiCall) => {
        status = (body as { to_status: string }).to_status
        return { ...EQUIPMENT_FAULT, status, resolved_at: '2026-12-12T09:00:00Z' }
      },
    })
    await faultTable()

    await userEvent.click(screen.getByRole('button', { name: 'Arıza 8: detay' }))
    const dialog = await screen.findByRole('dialog', { name: 'Arıza 8' })
    await userEvent.click(
      await within(dialog).findByRole('button', { name: 'Çözüldü Olarak Kapat' }),
    )

    expect(
      await screen.findByText('Arıza 8: Çözüldü. 3 adet kullanılabilir stoğa döndü.'),
    ).toBeInTheDocument()
    expect(api.calls.find((call) => call.method === 'POST')?.body).toEqual({
      to_status: 'COZULDU',
    })
    // Çözüldü is final: no further step.
    await waitFor(() =>
      expect(
        within(dialog).queryByRole('button', { name: 'Çözüldü Olarak Kapat' }),
      ).not.toBeInTheDocument(),
    )
  })

  it('a refused step shows the rule', async () => {
    openFaults('TEKNIK_PERSONEL', {
      'POST /api/v1/faults/:id/transitions': apiError(
        409,
        'BUSINESS_RULE',
        'Arıza Açık durumundan Onarımda durumuna geçemez. Sıradaki adım: İncelemede.',
        { rule: 'FR-34' },
      ),
    })
    await faultTable()

    await userEvent.click(screen.getByRole('button', { name: 'Arıza 7: detay' }))
    const dialog = await screen.findByRole('dialog', { name: 'Arıza 7' })
    await userEvent.click(await within(dialog).findByRole('button', { name: 'İncelemeye Al' }))

    expect(await within(dialog).findByRole('alert')).toHaveTextContent('Sıradaki adım: İncelemede.')
  })

  it.each<Role>(['DEPO_SORUMLUSU', 'YONETICI'])(
    '%s sees the detail without step buttons',
    async (role) => {
      openFaults(role)
      await faultTable()

      await userEvent.click(screen.getByRole('button', { name: 'Arıza 7: detay' }))
      const dialog = await screen.findByRole('dialog', { name: 'Arıza 7' })
      await within(dialog).findByText('Çimlerde yıpranma var.')

      expect(
        within(dialog).queryByRole('button', { name: 'İncelemeye Al' }),
      ).not.toBeInTheDocument()
      expect(within(dialog).queryByLabelText('Not')).not.toBeInTheDocument()
    },
  )

  it('a resolved fault has no next step', async () => {
    openFaults('TEKNIK_PERSONEL', {
      'GET /api/v1/faults/:id': {
        ...FAULT,
        status: 'COZULDU',
        resolved_at: '2026-12-12T09:00:00Z',
        resolution_note: 'Direk değiştirildi',
      },
    })
    await faultTable()

    await userEvent.click(screen.getByRole('button', { name: 'Arıza 7: detay' }))
    const dialog = await screen.findByRole('dialog', { name: 'Arıza 7' })

    expect(await within(dialog).findByText('Direk değiştirildi')).toBeInTheDocument()
    expect(within(dialog).getByText('12.12.2026 12:00')).toBeInTheDocument()
    for (const name of ['İncelemeye Al', 'Onarıma Al', 'Çözüldü Olarak Kapat']) {
      expect(within(dialog).queryByRole('button', { name })).not.toBeInTheDocument()
    }
  })

  it('Teknik Personel sees a required-reason scrap request action', async () => {
    const api = openFaults('TEKNIK_PERSONEL', {
      'POST /api/v1/faults/:id/scrap-requests': {
        request_id: 9,
        fault_id: 8,
        equipment_id: 9,
        quantity: 1,
        reason: 'Hurda',
        requested_by: 3,
        requested_at: '2026-12-14T10:00:00Z',
        status: 'BEKLIYOR',
        decided_by: null,
        decided_at: null,
        decision_note: null,
      },
    })
    await faultTable()
    await userEvent.click(screen.getByRole('button', { name: 'Arıza 8: detay' }))
    const dialog = await screen.findByRole('dialog', { name: 'Arıza 8' })
    const submit = within(dialog).getByRole('button', { name: 'Hurda Talebi Gönder' })
    expect(submit).toBeDisabled()
    await userEvent.type(within(dialog).getByLabelText('Hurda gerekçesi'), 'Hurda')
    expect(submit).toBeEnabled()
    await userEvent.click(submit)
    expect(api.calls.find((call) => call.path.endsWith('/scrap-requests'))?.body).toEqual({
      quantity: 1,
      reason: 'Hurda',
    })
  })

  it('Depo Sorumlusu sees approve and reject for a pending request (P3-L4)', async () => {
    openFaults('DEPO_SORUMLUSU', SCRAP_ROUTES)
    await faultTable()
    expect(await screen.findByRole('button', { name: /hurda talebini onayla/ })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /hurda talebini reddet/ })).toBeInTheDocument()
  })

  it('Yonetici sees the scrap requests read-only, without approve or reject (P3-L4)', async () => {
    openFaults('YONETICI', SCRAP_ROUTES)
    const table = await screen.findByRole('table', { name: 'Bekleyen hurda talepleri' }, PAGE_LOAD)
    expect(within(table).getAllByRole('row')[1]).toHaveTextContent('Zeynep Arslan')
    expect(screen.queryByRole('button', { name: /hurda talebini onayla/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /hurda talebini reddet/ })).not.toBeInTheDocument()
  })

  it('Teknik Personel does not see the Hurda Talepleri card', async () => {
    const api = openFaults('TEKNIK_PERSONEL', SCRAP_ROUTES)
    await faultTable()
    expect(screen.queryByRole('heading', { name: 'Hurda Talepleri' })).not.toBeInTheDocument()
    expect(api.calls.some((call) => call.path === '/api/v1/faults/scrap-requests')).toBe(false)
  })
})

const PENDING = {
  request_id: 9,
  fault_id: 8,
  equipment_id: 9,
  quantity: 2,
  reason: 'Dikişleri açıldı',
  requested_by: 3,
  requested_at: '2026-12-14T10:00:00Z',
  status: 'BEKLIYOR',
  decided_by: null,
  decided_at: null,
  decision_note: null,
  // P3-L4: the name comes with the request - no call to the Yönetici-only /users list.
  requested_by_name: 'Zeynep Arslan',
  decided_by_name: null,
}
const SCRAP_ROUTES = {
  'GET /api/v1/faults/scrap-requests': [PENDING],
}

const userListCalls = (calls: ApiCall[]) => calls.filter((call) => call.path === '/api/v1/users')

describe('Arıza Takibi — Kullanılamaz Ekipmanlar and Hurda Talepleri (UI-3)', () => {
  it('lists the unusable equipment with Miktar, a Neden badge and a fault link', async () => {
    openFaults('DEPO_SORUMLUSU')
    const table = await screen.findByRole('table', { name: 'Kullanılamaz ekipman listesi' })

    const headers = within(table)
      .getAllByRole('columnheader')
      .map((cell) => cell.textContent)
    expect(headers).toEqual(['Ürün', 'Kategori', 'Miktar', 'Neden', 'İlgili arıza'])
    const row = within(table).getAllByRole('row')[1]
    expect(row).toHaveTextContent('Futbol Topu')
    expect(row).toHaveTextContent('Toplar')
    expect(row).toHaveTextContent('3 adet')
    expect(within(row).getByText('Arızalı')).toBeInTheDocument()

    await userEvent.click(within(row).getByRole('button', { name: 'Arıza #8' }))
    expect(await screen.findByRole('dialog', { name: 'Arıza 8' })).toBeInTheDocument()
  })

  it('shows a serial-numbered unit by its serial no and scrapped units as Hurda', async () => {
    openFaults('DEPO_SORUMLUSU', {
      'GET /api/v1/faults/unusable-equipment': {
        items: [
          {
            equipment_id: 4,
            name: 'Kale Filesi',
            category: { category_id: 2, category_name: 'Saha' },
            serial_no: 'SN-000004',
            track_type: 'SERINO',
            status: 'HURDA',
            stock_qty: 0,
            faulty_qty: 0,
            open_fault_count: 0,
            reason: 'hurdaya_ayrilmis',
            fault_ids: [],
            reported_at: null,
          },
        ],
        total: 1,
        page: 1,
        page_size: 20,
      },
    })
    const table = await screen.findByRole('table', { name: 'Kullanılamaz ekipman listesi' })
    const row = within(table).getAllByRole('row')[1]
    expect(row).toHaveTextContent('SN-000004')
    expect(within(row).getByText('Hurda')).toBeInTheDocument()
    expect(within(row).queryByRole('button')).not.toBeInTheDocument()
  })

  it('filters the unusable list with the shared search and reason select', async () => {
    const api = openFaults('DEPO_SORUMLUSU')
    await screen.findByRole('table', { name: 'Kullanılamaz ekipman listesi' })
    const user = userEvent.setup()
    const lastQuery = () =>
      api.calls.filter((call) => call.path.endsWith('/unusable-equipment')).at(-1)?.query

    await user.selectOptions(
      screen.getByRole('combobox', { name: 'Kullanılamaz ekipman nedeni' }),
      'Hurda',
    )
    await waitFor(() => expect(lastQuery()?.get('reason')).toBe('hurdaya_ayrilmis'))
    await user.type(screen.getByRole('searchbox', { name: 'Kullanılamaz ekipman ara' }), 'Top')
    await waitFor(() => expect(lastQuery()?.get('q')).toBe('Top'))
  })

  it('lists waiting scrap requests as a table with names, without the user list', async () => {
    const api = openFaults('DEPO_SORUMLUSU', SCRAP_ROUTES)
    const table = await screen.findByRole('table', { name: 'Bekleyen hurda talepleri' })

    const headers = within(table)
      .getAllByRole('columnheader')
      .map((cell) => cell.textContent)
    expect(headers).toEqual(['Arıza', 'Ürün', 'Miktar', 'Gerekçe', 'Talep eden', 'Tarih', 'İşlem'])
    const row = within(table).getAllByRole('row')[1]
    await waitFor(() => expect(row).toHaveTextContent('Futbol Topu'))
    await waitFor(() => expect(row).toHaveTextContent('Zeynep Arslan'))
    expect(row).toHaveTextContent('2 adet')
    expect(row).toHaveTextContent('Dikişleri açıldı')
    expect(row).toHaveTextContent('14.12.2026')
    expect(within(row).getByRole('button', { name: 'Arıza #8' })).toBeInTheDocument()
    expect(userListCalls(api.calls)).toEqual([])
    expect(api.unhandled).toEqual([])
  })

  it('shows the Yönetici the same columns without İşlem and without the user list', async () => {
    const api = openFaults('YONETICI', SCRAP_ROUTES)
    const table = await screen.findByRole('table', { name: 'Bekleyen hurda talepleri' })

    expect(
      within(table)
        .getAllByRole('columnheader')
        .map((cell) => cell.textContent),
    ).toEqual(['Arıza', 'Ürün', 'Miktar', 'Gerekçe', 'Talep eden', 'Tarih'])
    expect(within(table).getAllByRole('row')[1]).toHaveTextContent('Zeynep Arslan')
    expect(userListCalls(api.calls)).toEqual([])
  })

  it('falls back to the user number when the name is missing', async () => {
    openFaults('DEPO_SORUMLUSU', {
      'GET /api/v1/faults/scrap-requests': [{ ...PENDING, requested_by_name: null }],
    })
    const table = await screen.findByRole('table', { name: 'Bekleyen hurda talepleri' })
    expect(within(table).getAllByRole('row')[1]).toHaveTextContent('Kullanıcı #3')
  })

  it('Onayla approves the request at once', async () => {
    const api = openFaults('DEPO_SORUMLUSU', {
      ...SCRAP_ROUTES,
      'POST /api/v1/faults/scrap-requests/:id/approve': { ...PENDING, status: 'ONAYLANDI' },
    })
    await userEvent.click(
      await screen.findByRole('button', { name: 'Arıza #8: hurda talebini onayla' }),
    )

    await waitFor(() =>
      expect(api.calls.some((call) => call.path.endsWith('/scrap-requests/9/approve'))).toBe(true),
    )
    expect(await screen.findByText('Arıza #8: hurda talebi onaylandı.')).toBeInTheDocument()
  })

  it('Reddet asks for the reason and sends it', async () => {
    const api = openFaults('DEPO_SORUMLUSU', {
      ...SCRAP_ROUTES,
      'POST /api/v1/faults/scrap-requests/:id/reject': { ...PENDING, status: 'REDDEDILDI' },
    })
    await userEvent.click(
      await screen.findByRole('button', { name: 'Arıza #8: hurda talebini reddet' }),
    )
    const dialog = await screen.findByRole('dialog', {
      name: 'Arıza #8: hurda talebini reddet',
    })
    const confirm = within(dialog).getByRole('button', { name: 'Reddet' })
    expect(confirm).toBeDisabled()
    expect(api.calls.some((call) => call.path.endsWith('/reject'))).toBe(false)

    await userEvent.type(within(dialog).getByLabelText(/Ret gerekçesi/), 'Onarılabilir')
    await userEvent.click(confirm)

    await waitFor(() =>
      expect(
        api.calls.find((call) => call.path.endsWith('/scrap-requests/9/reject'))?.body,
      ).toEqual({ note: 'Onarılabilir' }),
    )
    expect(await screen.findByText('Arıza #8: hurda talebi reddedildi.')).toBeInTheDocument()
  })

  it('shows an empty state when no scrap request is waiting', async () => {
    openFaults('DEPO_SORUMLUSU')
    expect(
      await screen.findByRole('heading', { name: 'Bekleyen hurda talebi yok' }, PAGE_LOAD),
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        'Teknik Personelin gönderdiği hurda talepleri onayınız için burada listelenir.',
      ),
    ).toBeInTheDocument()
  })

  it('tells the Yönetici in the empty state that the Depo Sorumlusu decides', async () => {
    openFaults('YONETICI')
    expect(
      await screen.findByText(/onay ve ret Depo Sorumlusundadır/, undefined, PAGE_LOAD),
    ).toBeInTheDocument()
  })
})

describe('Soyunma odası arıza derecesi (P3-Hi4, #133)', () => {
  const created = ({ body }: ApiCall) => ({ ...FAULT, ...(body as object), fault_id: 21 })

  it('asks for the degree only when a changing room is chosen', async () => {
    openFaults('TEKNIK_PERSONEL')
    await faultTable()

    await userEvent.selectOptions(screen.getByLabelText('Ekipman / Saha seçin'), 'SAHA:2')
    expect(screen.queryByLabelText('Arıza derecesi')).not.toBeInTheDocument()
    await userEvent.selectOptions(screen.getByLabelText('Ekipman / Saha seçin'), 'SAHA:5')
    const degree = screen.getByLabelText('Arıza derecesi')
    expect(
      within(degree)
        .getAllByRole('option')
        .map((o) => o.textContent),
    ).toEqual(['Derece seçin', 'Küçük (oda açık kalır)', 'Büyük (oda kapanır)'])
  })

  it('a changing-room fault without a degree is not sent', async () => {
    const api = openFaults('TEKNIK_PERSONEL', { 'POST /api/v1/faults': created })
    await faultTable()

    await userEvent.selectOptions(screen.getByLabelText('Ekipman / Saha seçin'), 'SAHA:5')
    await userEvent.type(screen.getByLabelText('Arıza açıklaması'), 'Duşlar çalışmıyor')
    await userEvent.click(screen.getByRole('button', { name: 'Arıza Bildir' }))

    expect(
      await screen.findByText('Soyunma odası arızası için derece seçin: Küçük veya Büyük.'),
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Arıza derecesi')).toHaveFocus()
    expect(api.calls.filter((call) => call.method === 'POST')).toEqual([])
  })

  it('sends the degree for a changing room', async () => {
    const api = openFaults('DEPO_SORUMLUSU', { 'POST /api/v1/faults': created })
    await faultTable()

    await userEvent.selectOptions(screen.getByLabelText('Ekipman / Saha seçin'), 'SAHA:5')
    await userEvent.type(screen.getByLabelText('Arıza açıklaması'), 'Su bastı')
    await userEvent.selectOptions(screen.getByLabelText('Arıza derecesi'), 'BUYUK')
    await userEvent.click(screen.getByRole('button', { name: 'Arıza Bildir' }))

    expect(await screen.findByText('Arıza bildirildi. Arıza no: 21.')).toBeInTheDocument()
    expect(api.calls.find((call) => call.method === 'POST')?.body).toEqual({
      facility_id: 5,
      description: 'Su bastı',
      severity: 'ORTA',
      room_fault_degree: 'BUYUK',
    })
  })

  it('a degree chosen for a room is not sent after switching to another area', async () => {
    const api = openFaults('TEKNIK_PERSONEL', { 'POST /api/v1/faults': created })
    await faultTable()

    await userEvent.selectOptions(screen.getByLabelText('Ekipman / Saha seçin'), 'SAHA:5')
    await userEvent.selectOptions(screen.getByLabelText('Arıza derecesi'), 'KUCUK')
    await userEvent.selectOptions(screen.getByLabelText('Ekipman / Saha seçin'), 'SAHA:2')
    await userEvent.type(screen.getByLabelText('Arıza açıklaması'), 'Çizgiler silinmiş')
    await userEvent.click(screen.getByRole('button', { name: 'Arıza Bildir' }))

    await screen.findByText('Arıza bildirildi. Arıza no: 21.')
    expect(api.calls.find((call) => call.method === 'POST')?.body).not.toHaveProperty(
      'room_fault_degree',
    )
  })

  it('a server message about the degree is shown at the degree field', async () => {
    const message = 'Soyunma odası arızası için derece seçin: Küçük veya Büyük.'
    openFaults('TEKNIK_PERSONEL', {
      'POST /api/v1/faults': apiError(400, 'VALIDATION_ERROR', 'Girilen bilgiler geçersiz.', {
        details: { fields: { room_fault_degree: message } },
      }),
    })
    await faultTable()

    await userEvent.selectOptions(screen.getByLabelText('Ekipman / Saha seçin'), 'SAHA:5')
    await userEvent.type(screen.getByLabelText('Arıza açıklaması'), 'Dolaplar bozuk')
    await userEvent.selectOptions(screen.getByLabelText('Arıza derecesi'), 'KUCUK')
    await userEvent.click(screen.getByRole('button', { name: 'Arıza Bildir' }))

    expect(await screen.findByText(message)).toBeInTheDocument()
    expect(screen.getByLabelText('Arıza derecesi')).toHaveAttribute('aria-invalid', 'true')
  })
})

describe('Arıza derecesi ayrıntıda (P3-Hi4, #133)', () => {
  const ROOM_FAULT = {
    ...FAULT,
    fault_id: 30,
    facility_id: 5,
    facility_name: 'Soyunma Odası A',
    room_fault_degree: 'BUYUK',
  }

  it('shows the degree of a changing-room fault', async () => {
    openFaults('TEKNIK_PERSONEL', {
      'GET /api/v1/faults': { items: [ROOM_FAULT], total: 1, page: 1, page_size: 20 },
      'GET /api/v1/faults/:id': ROOM_FAULT,
    })
    await faultTable()

    await userEvent.click(screen.getByRole('button', { name: 'Arıza 30: detay' }))
    const dialog = await screen.findByRole('dialog', { name: 'Arıza 30' })

    expect(within(dialog).getByText('Arıza derecesi')).toBeInTheDocument()
    expect(within(dialog).getByText('Büyük (oda kapanır)')).toBeInTheDocument()
  })

  it('other faults show no degree', async () => {
    openFaults('TEKNIK_PERSONEL')
    await faultTable()

    await userEvent.click(screen.getByRole('button', { name: 'Arıza 7: detay' }))
    const dialog = await screen.findByRole('dialog', { name: 'Arıza 7' })

    expect(within(dialog).queryByText('Arıza derecesi')).not.toBeInTheDocument()
  })
})

describe('Büyük oda arızasında alternatif soyunma odaları (#133)', () => {
  const answer =
    (alternatives: { facility_id: number; name: string }[]) =>
    ({ body }: ApiCall) => {
      const sent = body as { facility_id?: number; room_fault_degree?: string }
      const isRoom = sent.facility_id === 5
      return {
        ...FAULT,
        ...(body as object),
        fault_id: 40,
        facility_name: isRoom ? 'Soyunma Odası A' : 'Saha 2',
        room_fault_degree: sent.room_fault_degree ?? null,
        alternative_rooms: alternatives,
      }
    }

  async function reportRoom(degree: 'KUCUK' | 'BUYUK', target = 'SAHA:5') {
    await faultTable()
    await userEvent.selectOptions(screen.getByLabelText('Ekipman / Saha seçin'), target)
    await userEvent.type(screen.getByLabelText('Arıza açıklaması'), 'Su bastı')
    if (target === 'SAHA:5') {
      await userEvent.selectOptions(screen.getByLabelText('Arıza derecesi'), degree)
    }
    await userEvent.click(screen.getByRole('button', { name: 'Arıza Bildir' }))
    await screen.findByText('Arıza bildirildi. Arıza no: 40.')
  }

  it('lists one alternative room after a major fault', async () => {
    openFaults('TEKNIK_PERSONEL', {
      'POST /api/v1/faults': answer([{ facility_id: 6, name: 'Soyunma Odası B' }]),
    })
    await reportRoom('BUYUK')

    expect(screen.getByText('Soyunma Odası A için büyük arıza bildirildi.')).toBeInTheDocument()
    expect(screen.getByText('Kullanılabilecek soyunma odaları:')).toBeInTheDocument()
    const list = screen.getByRole('list', { name: 'Alternatif soyunma odaları' })
    expect(
      within(list)
        .getAllByRole('listitem')
        .map((li) => li.textContent),
    ).toEqual(['Soyunma Odası B'])
  })

  it('lists every alternative room in the order the server sends', async () => {
    openFaults('DEPO_SORUMLUSU', {
      'POST /api/v1/faults': answer([
        { facility_id: 6, name: 'Soyunma Odası B' },
        { facility_id: 8, name: 'Soyunma Odası C' },
      ]),
    })
    await reportRoom('BUYUK')

    const list = screen.getByRole('list', { name: 'Alternatif soyunma odaları' })
    expect(
      within(list)
        .getAllByRole('listitem')
        .map((li) => li.textContent),
    ).toEqual(['Soyunma Odası B', 'Soyunma Odası C'])
  })

  it('says so when no other room is open', async () => {
    openFaults('YONETICI', { 'POST /api/v1/faults': answer([]) })
    await reportRoom('BUYUK')

    expect(
      screen.getByText('Bu alanda kullanıma açık başka soyunma odası yok.'),
    ).toBeInTheDocument()
    expect(
      screen.queryByRole('list', { name: 'Alternatif soyunma odaları' }),
    ).not.toBeInTheDocument()
  })

  it('shows nothing for a minor fault', async () => {
    openFaults('TEKNIK_PERSONEL', { 'POST /api/v1/faults': answer([]) })
    await reportRoom('KUCUK')

    expect(screen.queryByText(/büyük arıza bildirildi/)).not.toBeInTheDocument()
    expect(screen.queryByText(/başka soyunma odası yok/)).not.toBeInTheDocument()
  })

  it('shows nothing for a fault of another area', async () => {
    openFaults('TEKNIK_PERSONEL', { 'POST /api/v1/faults': answer([]) })
    await reportRoom('BUYUK', 'SAHA:2')

    expect(screen.queryByText(/büyük arıza bildirildi/)).not.toBeInTheDocument()
    expect(screen.queryByText(/soyunma odaları/)).not.toBeInTheDocument()
  })

  it('the message goes away with the next report', async () => {
    let first = true
    openFaults('TEKNIK_PERSONEL', {
      'POST /api/v1/faults': (call: ApiCall) => {
        const result = answer(first ? [{ facility_id: 6, name: 'Soyunma Odası B' }] : [])(call)
        first = false
        return result
      },
    })
    await reportRoom('BUYUK')
    expect(screen.getByText('Soyunma Odası A için büyük arıza bildirildi.')).toBeInTheDocument()

    await userEvent.selectOptions(screen.getByLabelText('Ekipman / Saha seçin'), 'SAHA:2')
    await userEvent.type(screen.getByLabelText('Arıza açıklaması'), 'Çizgiler silinmiş')
    await userEvent.click(screen.getByRole('button', { name: 'Arıza Bildir' }))

    await waitFor(() =>
      expect(screen.queryByText(/büyük arıza bildirildi/)).not.toBeInTheDocument(),
    )
  })
})

describe('Büyük oda arızasında erteleme sayısı (#133)', () => {
  const reply =
    (alternatives: { facility_id: number; name: string }[], postponed: number | null) =>
    ({ body }: ApiCall) => ({
      ...FAULT,
      ...(body as object),
      fault_id: 50,
      facility_name: 'Soyunma Odası A',
      room_fault_degree: (body as { room_fault_degree?: string }).room_fault_degree ?? null,
      alternative_rooms: alternatives,
      postponed_count: postponed,
    })

  async function reportBig(degree = 'BUYUK') {
    await faultTable()
    await userEvent.selectOptions(screen.getByLabelText('Ekipman / Saha seçin'), 'SAHA:5')
    await userEvent.type(screen.getByLabelText('Arıza açıklaması'), 'Su bastı')
    await userEvent.selectOptions(screen.getByLabelText('Arıza derecesi'), degree)
    await userEvent.click(screen.getByRole('button', { name: 'Arıza Bildir' }))
    await screen.findByText('Arıza bildirildi. Arıza no: 50.')
  }

  it('shows how many reservations were postponed when no room is left', async () => {
    openFaults('TEKNIK_PERSONEL', { 'POST /api/v1/faults': reply([], 3) })
    await reportBig()

    // The warning under the form (the toast is a status region too).
    const alert = screen
      .getByText('Soyunma Odası A için büyük arıza bildirildi.')
      .closest('[role="status"]') as HTMLElement
    expect(
      within(alert).getByText('Bu alanda kullanıma açık başka soyunma odası yok.', {
        exact: false,
      }),
    ).toBeInTheDocument()
    expect(
      within(alert).getByText(
        '3 randevu ertelendi. Onarım daha uzun sürerse Kapanışlar sekmesinden daha uzun bir kapanış ekleyin.',
      ),
    ).toBeInTheDocument()
  })

  it('shows zero when the area had no reservation left today', async () => {
    openFaults('YONETICI', { 'POST /api/v1/faults': reply([], 0) })
    await reportBig()

    expect(
      screen.getByText(
        '0 randevu ertelendi. Onarım daha uzun sürerse Kapanışlar sekmesinden daha uzun bir kapanış ekleyin.',
      ),
    ).toBeInTheDocument()
  })

  it('says nothing about postponing when an alternative room exists', async () => {
    openFaults('DEPO_SORUMLUSU', {
      'POST /api/v1/faults': reply([{ facility_id: 6, name: 'Soyunma Odası B' }], null),
    })
    await reportBig()

    expect(screen.getByText('Soyunma Odası B')).toBeInTheDocument()
    expect(screen.queryByText(/randevu ertelendi/)).not.toBeInTheDocument()
  })

  it('says nothing about postponing for a repeated report on a closed room', async () => {
    openFaults('TEKNIK_PERSONEL', { 'POST /api/v1/faults': reply([], null) })
    await reportBig()

    expect(
      screen.getByText('Bu alanda kullanıma açık başka soyunma odası yok.'),
    ).toBeInTheDocument()
    expect(screen.queryByText(/randevu ertelendi/)).not.toBeInTheDocument()
  })

  it('a minor fault shows neither rooms nor a count', async () => {
    openFaults('TEKNIK_PERSONEL', { 'POST /api/v1/faults': reply([], null) })
    await reportBig('KUCUK')

    expect(screen.queryByText(/büyük arıza bildirildi/)).not.toBeInTheDocument()
    expect(screen.queryByText(/randevu ertelendi/)).not.toBeInTheDocument()
  })
})
