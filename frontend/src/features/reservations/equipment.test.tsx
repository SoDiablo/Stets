import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { apiError, jsonResponse, mockApi, type RouteHandler } from '../../test/api-mock'
import { addDays } from '../maintenance/plan-schema'
import { todayIso } from '../maintenance/record-schema'
import type { EquipmentRequestRow } from './api'

const TOMORROW = addDays(todayIso(), 1)
const SLOT = { starts_at: `${TOMORROW}T15:00:00Z`, ends_at: `${TOMORROW}T16:00:00Z` }

function open(role: string, path: string, routes: Record<string, unknown>) {
  const mock = mockApi({
    'GET /api/v1/auth/me': {
      user_id: 9,
      full_name: 'Test Kullanıcı',
      email: 'test@test.local',
      role: { role_id: 2, role_name: role },
    },
    ...routes,
  } as unknown as Record<string, RouteHandler>)
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', path)
  render(<App />)
  return mock
}

const posted = (mock: ReturnType<typeof open>) =>
  mock.calls.filter((call) => call.method === 'POST').map(({ path, body }) => ({ path, body }))

describe('equipment in the booking form (P3-H3)', () => {
  const routes = (status: string) => ({
    'GET /api/v1/reservations/areas': [
      {
        facility_id: 1,
        name: 'Tenis Kortu 1',
        area_type: 'TENIS',
        location: null,
        opens_at: '18:00:00',
        closes_at: '19:00:00',
      },
    ],
    'GET /api/v1/reservations/areas/:id/slots': {
      facility_id: 1,
      last_day: addDays(TOMORROW, 13),
      days: [{ day: TOMORROW, slots: [{ ...SLOT, state: 'BOS' }] }],
    },
    'GET /api/v1/reservations/areas/:id/equipment': [
      { equipment_id: 3, name: 'Raket', unit: 'adet', max_qty: 2 },
      { equipment_id: 4, name: 'Tenis Topu', unit: 'adet', max_qty: 6 },
    ],
    'GET /api/v1/me/reservations': { upcoming: [], past: [] },
    'GET /api/v1/access/my-history': [],
    'POST /api/v1/reservations': jsonResponse(
      { reservation_id: 5, equipment: [{ equipment_id: 3, status }] },
      201,
    ),
  })

  it('sends the chosen products and the note, and says when Depo decides', async () => {
    const mock = open('UYE', '/randevularim/yeni', routes('BEKLIYOR'))
    await userEvent.selectOptions(await screen.findByLabelText('Branş'), 'TENIS')
    await userEvent.click(await screen.findByRole('button', { name: /18:00/ }))
    const dialog = within(await screen.findByRole('dialog'))
    const racket = await dialog.findByRole('textbox', { name: /Raket/ })
    expect(dialog.queryByLabelText(/Depo notu/)).not.toBeInTheDocument()

    await userEvent.clear(racket)
    await userEvent.type(racket, '2')
    await userEvent.type(dialog.getByLabelText(/Depo notu/), ' 2 kişiyiz ')
    await userEvent.click(dialog.getByRole('button', { name: 'Randevuyu Oluştur' }))

    expect(await screen.findByText(/Ekipman talebi Depo onayını bekliyor/)).toBeInTheDocument()
    expect(posted(mock)[0].body).toEqual({
      facility_id: 1,
      starts_at: SLOT.starts_at,
      equipment: [{ equipment_id: 3, quantity: 2 }],
      equipment_note: '2 kişiyiz',
    })
  })
})

describe('Ekipman Talepleri', () => {
  const request = (values: Partial<EquipmentRequestRow> = {}): EquipmentRequestRow => ({
    request_id: 7,
    facility_name: 'Tenis Kortu 1',
    member_name: 'Elif Şahin',
    ...SLOT,
    equipment_name: 'Raket',
    unit: 'adet',
    requested_qty: 2,
    approved_qty: null,
    note: '4 kişiyiz',
    status: 'BEKLIYOR',
    max_qty: 4,
    available_qty: 3,
    can_approve: true,
    can_reject: true,
    ...values,
  })
  const page = (...items: EquipmentRequestRow[]) => ({
    items,
    total: items.length,
    page: 1,
    page_size: 20,
  })
  const routes = (...items: EquipmentRequestRow[]) => ({
    'GET /api/v1/reservations/equipment-requests': page(...items),
    'GET /api/v1/reservations/equipment-limits': [],
    'POST /api/v1/reservations/equipment-requests/:id/approve': jsonResponse(null, 200),
    'POST /api/v1/reservations/equipment-requests/:id/reject': jsonResponse(null, 200),
  })
  const review = async () => {
    await userEvent.click(await screen.findByRole('button', { name: /Raket: incele$/ }))
    return within(await screen.findByRole('dialog'))
  }

  it('approves another quantity, at most the stock and the limit', async () => {
    const mock = open('DEPO_SORUMLUSU', '/ekipman-talepleri', routes(request()))
    const dialog = await review()
    expect(dialog.getByText(/^En fazla: 3/)).toBeInTheDocument()

    const quantity = dialog.getByRole('textbox', { name: 'Adet' })
    await userEvent.clear(quantity)
    await userEvent.type(quantity, '3')
    await userEvent.click(dialog.getByRole('button', { name: 'Talebi Onayla' }))

    expect(await screen.findByText(/^Talep onaylandı/)).toBeInTheDocument()
    expect(posted(mock)).toEqual([
      { path: '/api/v1/reservations/equipment-requests/7/approve', body: { quantity: 3 } },
    ])
  })

  it('needs a reason to reject', async () => {
    const mock = open('DEPO_SORUMLUSU', '/ekipman-talepleri', routes(request()))
    const dialog = await review()
    await userEvent.click(dialog.getByRole('button', { name: 'Reddet' }))
    await userEvent.click(dialog.getByRole('button', { name: 'Talebi Reddet' }))
    expect(dialog.getByText('Gerekçe en az 5 karakter olmalıdır.')).toBeInTheDocument()
    expect(posted(mock)).toEqual([])

    await userEvent.type(dialog.getByLabelText('Gerekçe'), 'Raketler bakımda')
    await userEvent.click(dialog.getByRole('button', { name: 'Talebi Reddet' }))

    expect(await screen.findByText('Talep reddedildi.')).toBeInTheDocument()
    expect(posted(mock)[0].body).toEqual({ reason: 'Raketler bakımda' })
  })

  it('lets a Yönetici reject and edit limits, but not approve', async () => {
    const mock = open('YONETICI', '/ekipman-talepleri', routes(request({ can_approve: false })))
    expect(await screen.findByRole('button', { name: 'Ürün Ekle' })).toBeInTheDocument()
    const dialog = await review()
    expect(dialog.queryByRole('button', { name: /Onay/ })).not.toBeInTheDocument()
    expect(dialog.queryByRole('textbox', { name: 'Adet' })).not.toBeInTheDocument()

    await userEvent.type(dialog.getByLabelText('Gerekçe'), 'Turnuva var')
    await userEvent.click(dialog.getByRole('button', { name: 'Talebi Reddet' }))

    expect(await screen.findByText('Talep reddedildi.')).toBeInTheDocument()
    expect(posted(mock)).toEqual([
      {
        path: '/api/v1/reservations/equipment-requests/7/reject',
        body: { reason: 'Turnuva var' },
      },
    ])
  })

  it('cannot approve without stock and shows why the server refused', async () => {
    open('DEPO_SORUMLUSU', '/ekipman-talepleri', {
      ...routes(request({ available_qty: 0 }), request({ request_id: 8, equipment_name: 'Top' })),
      'POST /api/v1/reservations/equipment-requests/:id/approve': apiError(
        409,
        'BUSINESS_RULE',
        'Bu kişinin gecikmiş zimmeti var.',
        { rule: 'BR-09' },
      ),
    })
    const dialog = await review()
    expect(dialog.getByText('Stokta ürün yok.', { exact: false })).toBeInTheDocument()
    expect(dialog.getByRole('button', { name: 'Talebi Onayla' })).toBeDisabled()
    await userEvent.click(dialog.getByRole('button', { name: 'Vazgeç' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())

    await userEvent.click(screen.getByRole('button', { name: /Top: incele$/ }))
    await userEvent.click(await screen.findByRole('button', { name: 'Talebi Onayla' }))
    expect(await screen.findByText('Bu kişinin gecikmiş zimmeti var.')).toBeInTheDocument()
  })

  it('adds a limit for an active product', async () => {
    const product = { serial_no: null, status: 'AKTIF' }
    const mock = open('DEPO_SORUMLUSU', '/ekipman-talepleri', {
      ...routes(),
      'GET /api/v1/equipment': {
        items: [
          { ...product, equipment_id: 3, name: 'Raket' },
          { ...product, equipment_id: 4, name: 'Eski Raket', status: 'PASIF' },
        ],
        total: 2,
        page: 1,
        page_size: 20,
      },
      'POST /api/v1/reservations/equipment-limits': jsonResponse({}, 200),
    })
    expect(await screen.findByText('İnceleme bekleyen talep yok')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Ürün Ekle' }))
    const dialog = within(await screen.findByRole('dialog'))
    await dialog.findByRole('option', { name: 'Raket' })
    expect(dialog.queryByRole('option', { name: 'Eski Raket' })).not.toBeInTheDocument()
    await userEvent.selectOptions(dialog.getByLabelText('Alan türü'), 'TENIS')
    await userEvent.click(dialog.getByRole('button', { name: 'Kaydet' }))
    expect(dialog.getByText('Ürün seçin.')).toBeInTheDocument()
    await userEvent.selectOptions(dialog.getByLabelText('Ürün'), '3')
    await userEvent.click(dialog.getByRole('button', { name: 'Kaydet' }))

    expect(await screen.findByText('Azami adet kaydedildi.')).toBeInTheDocument()
    expect(posted(mock)[0].body).toEqual({ area_type: 'TENIS', equipment_id: 3, max_qty: 1 })
  })
})
