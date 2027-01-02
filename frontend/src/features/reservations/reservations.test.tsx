import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { formatDate } from '../../shared/format'
import {
  apiError,
  jsonResponse,
  mockApi,
  type ApiCall,
  type RouteHandler,
} from '../../test/api-mock'
import type { BookableArea, Slot, SlotTable } from './api'
import { addDays } from '../maintenance/plan-schema'
import { todayIso } from '../maintenance/record-schema'

const TODAY = todayIso()
const TOMORROW = addDays(TODAY, 1)

const area = (id: number, name: string, type: BookableArea['area_type']): BookableArea => ({
  facility_id: id,
  name,
  area_type: type,
  location: null,
  opens_at: '18:00:00',
  closes_at: '20:00:00',
})
const AREAS = [
  area(1, 'Tenis Kortu 1', 'TENIS'),
  area(2, 'Halı Saha 1', 'HALI_SAHA'),
  area(3, 'Halı Saha 2', 'HALI_SAHA'),
]

/** 18:00 and 19:00 local (UTC+3) for 7 days; tomorrow 19:00 is taken, today 18:00 is past. */
function table(facilityId: number, start: string): SlotTable {
  const slot = (day: string, hour: number): Slot => ({
    starts_at: `${day}T${hour - 3}:00:00Z`,
    ends_at: `${day}T${hour - 2}:00:00Z`,
    state:
      day === TOMORROW && hour === 19 ? 'DOLU' : day === TODAY && hour === 18 ? 'GECMIS' : 'BOS',
  })
  return {
    facility_id: facilityId,
    last_day: addDays(TODAY, 14),
    days: Array.from({ length: 7 }, (_, n) => addDays(start, n)).map((day) => ({
      day,
      slots: [slot(day, 18), slot(day, 19)],
    })),
  }
}

function open(role: string, path: string, routes: Record<string, unknown> = {}) {
  const mock = mockApi({
    'GET /api/v1/auth/me': {
      user_id: 9,
      full_name: 'Test Kullanıcı',
      email: 'test@test.local',
      role: { role_id: 4, role_name: role },
    },
    'GET /api/v1/reservations/areas': AREAS,
    'GET /api/v1/reservations/areas/:id/slots': ({ params, query }: ApiCall) =>
      table(Number(params.id), query.get('start') ?? TODAY),
    'GET /api/v1/me/reservations': { upcoming: [], past: [] },
    'GET /api/v1/reservations/areas/:id/equipment': [],
    ...routes,
  } as unknown as Record<string, RouteHandler>)
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', path)
  render(<App />)
  return mock
}

const pickTennis = async () =>
  userEvent.selectOptions(await screen.findByLabelText('Branş'), 'TENIS')
const freeHour = () =>
  screen.findByRole('button', { name: new RegExp(` ${shown(TOMORROW)} 18:00`) })
const shown = (day: string) => day.split('-').reverse().join('.')

describe('Randevu Al (üye)', () => {
  it('books a free hour and returns to Randevularım', async () => {
    const api = open('UYE', '/randevularim/yeni', {
      'POST /api/v1/reservations': jsonResponse({ reservation_id: 5, equipment: [] }, 201),
    })
    await pickTennis()
    await userEvent.click(await freeHour())

    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText('Tenis Kortu 1')).toBeInTheDocument()
    expect(within(dialog).queryByLabelText('Üye')).not.toBeInTheDocument()
    await userEvent.click(within(dialog).getByRole('button', { name: 'Randevuyu Oluştur' }))

    expect(await screen.findByText(/^Randevu oluşturuldu: Tenis Kortu 1/)).toBeInTheDocument()
    expect(api.calls.find((call) => call.method === 'POST')?.body).toEqual({
      facility_id: 1,
      starts_at: `${TOMORROW}T15:00:00Z`,
    })
    await waitFor(() => expect(window.location.pathname).toBe('/randevularim'))
  })

  it('offers only free hours and the areas of the chosen branch', async () => {
    open('UYE', '/randevularim/yeni')
    await userEvent.selectOptions(await screen.findByLabelText('Branş'), 'HALI_SAHA')
    expect(screen.getByText('Branş ve alan seçin')).toBeInTheDocument()
    const areas = screen.getByLabelText('Alan')
    expect(within(areas).queryByText('Tenis Kortu 1')).not.toBeInTheDocument()
    await userEvent.selectOptions(areas, '3')

    const grid = await screen.findByRole('table')
    expect(within(grid).getAllByText('Dolu')).toHaveLength(1)
    expect(within(grid).getAllByText('Geçti')).toHaveLength(1)
    expect(within(grid).getAllByRole('button')).toHaveLength(12)
  })

  it('moves by week and stops at the last day that can be booked', async () => {
    const api = open('UYE', '/randevularim/yeni')
    await pickTennis()
    await freeHour()
    expect(screen.getByRole('button', { name: 'Önceki Hafta' })).toBeDisabled()

    await userEvent.click(screen.getByRole('button', { name: 'Sonraki Hafta' }))
    await userEvent.click(screen.getByRole('button', { name: 'Sonraki Hafta' }))

    expect(screen.getByRole('button', { name: 'Sonraki Hafta' })).toBeDisabled()
    const starts = api.calls
      .filter((call) => call.path.endsWith('/slots'))
      .map((call) => call.query.get('start'))
    expect(starts).toEqual([TODAY, addDays(TODAY, 7), addDays(TODAY, 8)])
  })

  it('shows why a booking failed and loads the hours again', async () => {
    const api = open('UYE', '/randevularim/yeni', {
      'POST /api/v1/reservations': apiError(409, 'CONFLICT', 'Bu saat dolu.'),
    })
    await pickTennis()
    await userEvent.click(await freeHour())
    await userEvent.click(await screen.findByRole('button', { name: 'Randevuyu Oluştur' }))

    expect(await screen.findByText('Bu saat dolu.')).toBeInTheDocument()
    await waitFor(() =>
      expect(api.calls.filter((call) => call.path.endsWith('/slots'))).toHaveLength(2),
    )
  })

  it('says so when no area can be booked', async () => {
    open('UYE', '/randevularim/yeni', { 'GET /api/v1/reservations/areas': [] })

    expect(await screen.findByText('Randevu alınabilecek alan yok')).toBeInTheDocument()
  })
})

describe('Randevular (personel)', () => {
  const MEMBER = { user_id: 42, full_name: 'Elif Şahin', email: 'elif@test.local', phone: null }
  const INFO = {
    ...MEMBER,
    phone: '0532 111 22 33',
    is_active: true,
    has_overdue_assignment: false,
    has_open_assignment_exception: false,
    subscriptions: [],
    makeup_hours: 0,
  }

  it('books for the chosen active member', async () => {
    const api = open('TEKNIK_PERSONEL', '/randevular/yeni', {
      'GET /api/v1/members': {
        items: [
          { ...MEMBER, is_active: true },
          { ...MEMBER, user_id: 43, full_name: 'Pasif Üye', is_active: false },
        ],
        total: 2,
        page: 1,
        page_size: 20,
      },
      'GET /api/v1/reservations/members/42': INFO,
      'GET /api/v1/reservations': { items: [], total: 0, page: 1, page_size: 20 },
      'GET /api/v1/facilities': { items: [], total: 0, page: 1, page_size: 100 },
      'POST /api/v1/reservations': jsonResponse({ reservation_id: 5, equipment: [] }, 201),
    })
    await pickTennis()
    await userEvent.click(await freeHour())
    const dialog = await screen.findByRole('dialog')
    const save = within(dialog).getByRole('button', { name: 'Randevuyu Oluştur' })
    await userEvent.click(save)
    expect(within(dialog).getByText('Randevunun sahibi olan üyeyi seçin.')).toBeInTheDocument()

    const search = within(dialog).getByRole('combobox', { name: 'Üye' })
    await userEvent.type(search, 'eli')
    await within(dialog).findByRole('option', { name: /Elif Şahin/ })
    expect(within(dialog).queryByRole('option', { name: /Pasif Üye/ })).not.toBeInTheDocument()
    await userEvent.click(within(dialog).getByRole('option', { name: /Elif Şahin/ }))
    const card = await within(dialog).findByRole('region', { name: 'Seçilen üye' })
    expect(card).toHaveTextContent('Elif Şahin')
    await userEvent.click(save)

    await waitFor(() => expect(window.location.pathname).toBe('/randevular'))
    expect(api.calls.find((call) => call.method === 'POST')?.body).toMatchObject({
      member_user_id: 42,
    })
  })

  const chooseElif = async (role: string, info: object) => {
    const api = open(role, '/randevular/yeni', {
      'GET /api/v1/members': {
        items: [
          { ...MEMBER, is_active: true, role: { role_id: 4, role_name: 'UYE' }, person_id: 7 },
        ],
        total: 1,
        page: 1,
        page_size: 20,
      },
      'GET /api/v1/reservations/members/42': () => info,
      'PATCH /api/v1/members/42': MEMBER,
    })
    await pickTennis()
    await userEvent.click(await freeHour())
    await userEvent.type(await screen.findByRole('combobox', { name: 'Üye' }), 'eli')
    await userEvent.click(await screen.findByRole('option', { name: /Elif/ }))
    return { api, card: await screen.findByRole('region', { name: 'Seçilen üye' }) }
  }

  it('shows phone, subscription, package and make-up hours of the member', async () => {
    const { card } = await chooseElif('TEKNIK_PERSONEL', {
      ...INFO,
      subscriptions: [
        {
          subscription_id: 1,
          subscription_type: 'PAKET',
          ends_on: '2027-02-01',
          remaining_hours: 5,
        },
      ],
      makeup_hours: 2,
    })

    expect(await within(card).findByText('0532 111 22 33')).toBeInTheDocument()
    expect(card).toHaveTextContent('Paket (01.02.2027)')
    expect(card).toHaveTextContent('Kalan paket saati5')
    expect(card).toHaveTextContent('Telafi saati2')
  })

  it('warns about an overdue zimmet and a missing phone, and shows — without a subscription', async () => {
    const { card } = await chooseElif('TEKNIK_PERSONEL', {
      ...INFO,
      phone: null,
      has_overdue_assignment: true,
    })

    expect(await within(card).findByText(/Bu üyenin gecikmiş zimmeti var/)).toBeInTheDocument()
    expect(within(card).getByText(/randevu yapılamaz/)).toBeInTheDocument()
    expect(card).toHaveTextContent('Abonelik—')
    expect(card).toHaveTextContent('Telafi saati—')
  })

  it.each(['YONETICI', 'TEKNIK_PERSONEL'])(
    'lets %s add the missing phone without losing the booking',
    async (role) => {
      const info = { ...INFO, phone: null as string | null }
      const { api, card } = await chooseElif(role, info)
      await within(card).findByText(/randevu yapılamaz/)
      await userEvent.click(within(card).getByRole('button', { name: 'Üye bilgilerini düzenle' }))

      const editor = screen.getByRole('dialog', { name: 'Üyeyi Düzenle' })
      await userEvent.type(within(editor).getByLabelText('Telefon'), '05334445566')
      info.phone = '0533 444 55 66'
      await userEvent.click(within(editor).getByRole('button', { name: 'Değişiklikleri Kaydet' }))

      await waitFor(() => expect(card).toHaveTextContent('0533 444 55 66'))
      expect(within(card).queryByText(/randevu yapılamaz/)).not.toBeInTheDocument()
      expect(screen.getByRole('dialog', { name: 'Randevu oluşturulsun mu?' })).toBeInTheDocument()
      expect(api.calls.find((call) => call.method === 'PATCH')?.body).toEqual({
        full_name: 'Elif Şahin',
        phone: '05334445566',
      })
      expect(api.calls.some((call) => call.method === 'POST')).toBe(false)
    },
  )

  it('opens with the area and day chosen last in this session', async () => {
    window.sessionStorage.setItem(
      'stets.v1.lastBooking',
      JSON.stringify({ sport: 'HALI_SAHA', areaId: '3', start: TOMORROW }),
    )
    open('TEKNIK_PERSONEL', '/randevular/yeni')

    expect(await screen.findByLabelText('Alan')).toHaveValue('3')
    expect(screen.getByLabelText('Başlangıç günü')).toHaveValue(formatDate(TOMORROW))
    await userEvent.selectOptions(screen.getByLabelText('Alan'), '2')
    expect(window.sessionStorage.getItem('stets.v1.lastBooking')).toContain('"areaId":"2"')
  })

  it('does not open on a day that is over', async () => {
    window.sessionStorage.setItem(
      'stets.v1.lastBooking',
      JSON.stringify({ sport: 'TENIS', areaId: '1', start: addDays(TODAY, -3) }),
    )
    open('TEKNIK_PERSONEL', '/randevular/yeni')

    expect(await screen.findByLabelText('Başlangıç günü')).toHaveValue(formatDate(TODAY))
  })

  it('lists today first and filters by area', async () => {
    const api = open('YONETICI', '/randevular', {
      'GET /api/v1/facilities': {
        items: [{ facility_id: 1, name: 'Tenis Kortu 1' }],
        total: 1,
        page: 1,
        page_size: 100,
      },
      'GET /api/v1/reservations': {
        items: [
          {
            reservation_id: 5,
            facility_id: 1,
            facility_name: 'Tenis Kortu 1',
            member_user_id: 42,
            member_name: 'Elif Şahin',
            created_by_name: 'Deniz Teknik',
            starts_at: '2027-01-05T15:00:00Z',
            ends_at: '2027-01-05T16:00:00Z',
            status: 'ERTELENDI',
            status_reason: 'Zemin onarımı',
            is_fixed_hour: true,
            can_cancel: false,
          },
        ],
        total: 1,
        page: 1,
        page_size: 20,
      },
    })

    const row = (await screen.findByText('05.01.2027 18:00–19:00')).closest('tr')!
    for (const text of ['Elif Şahin', 'Sabit saat', 'Deniz Teknik', 'Ertelendi', 'Zemin onarımı'])
      expect(within(row).getByText(text)).toBeInTheDocument()
    await userEvent.selectOptions(screen.getByLabelText('Alan'), '1')

    const lists = () => api.calls.filter((call) => call.path === '/api/v1/reservations')
    await waitFor(() => expect(lists()).toHaveLength(2))
    expect(lists()[0].query.get('day')).toBe(TODAY)
    expect(lists()[1].query.get('facility_id')).toBe('1')
  })

  it.each([
    [true, 'Randevu iptal edildi, üyenin saat hakkı iade edildi.'],
    [false, 'Randevu iptal edildi.'],
  ])('cancels after a confirmation (hour returned: %s)', async (credit_returned, message) => {
    const row = (id: number, member: string, canCancel: boolean) => ({
      reservation_id: id,
      facility_id: 1,
      facility_name: 'Tenis Kortu 1',
      member_user_id: 42,
      member_name: member,
      created_by_name: member,
      starts_at: '2027-01-05T15:00:00Z',
      ends_at: '2027-01-05T16:00:00Z',
      status: 'AKTIF',
      status_reason: null,
      is_fixed_hour: false,
      can_cancel: canCancel,
    })
    const api = open('TEKNIK_PERSONEL', '/randevular', {
      'GET /api/v1/facilities': { items: [], total: 0, page: 1, page_size: 100 },
      'GET /api/v1/reservations': {
        items: [row(5, 'Elif Şahin', true), row(6, 'Can Öztürk', false)],
        total: 2,
        page: 1,
        page_size: 20,
      },
      'POST /api/v1/reservations/:id/cancel': { credit_returned },
    })

    await userEvent.click(await screen.findByRole('button', { name: /^Elif Şahin.*iptal et$/ }))
    expect(screen.queryByRole('button', { name: /^Can Öztürk.*iptal et$/ })).toBeNull()
    expect(api.calls.some((call) => call.method === 'POST')).toBe(false)
    await userEvent.click(screen.getByRole('button', { name: 'Randevuyu İptal Et' }))

    expect(await screen.findByText(message)).toBeInTheDocument()
    expect(api.calls.find((call) => call.method === 'POST')?.path).toBe(
      '/api/v1/reservations/5/cancel',
    )
  })
})
