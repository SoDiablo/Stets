import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { apiError, jsonResponse, mockApi, type RouteHandler } from '../../test/api-mock'
import type { MyReservation, MySubscription } from './my-api'

const HOUR = 3_600_000
const inHours = (hours: number) => new Date(Date.now() + hours * HOUR).toISOString()

function booking(overrides: Partial<MyReservation> = {}): MyReservation {
  return {
    reservation_id: 7,
    facility_name: 'Tenis Kortu 1',
    starts_at: '2027-01-05T15:00:00Z',
    ends_at: '2027-01-05T16:00:00Z',
    status: 'AKTIF',
    status_reason: null,
    can_cancel: true,
    free_cancel_until: inHours(2),
    equipment: [],
    ...overrides,
  }
}

function subscription(overrides: Partial<MySubscription> = {}): MySubscription {
  return {
    subscription_id: 1,
    subscription_type: 'PAKET',
    facility_name: null,
    starts_on: '2027-01-01',
    ends_on: '2027-01-31',
    days_left: 20,
    grace_ends_on: '2027-02-05',
    package_hours: 8,
    remaining_hours: 3,
    fixed_weekday: null,
    fixed_start_time: null,
    payment_status: 'ODEME_BEKLENIYOR',
    renewal_requested: false,
    has_started: true,
    next_period: { starts_on: '2027-02-01', ends_on: '2027-03-03' },
    ...overrides,
  }
}

function open(path: string, routes: Record<string, unknown>) {
  const mock = mockApi({
    'GET /api/v1/auth/me': {
      user_id: 9,
      full_name: 'Elif Şahin',
      email: 'elif@test.local',
      role: { role_id: 4, role_name: 'UYE' },
    },
    ...routes,
  } as unknown as Record<string, RouteHandler>)
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', path)
  render(<App />)
  return mock
}
const card = async (name: string) =>
  within((await screen.findByRole('heading', { name })).closest('section')!)

describe('Randevularım', () => {
  const openWith = (upcoming: MyReservation[], past: MyReservation[] = [], extra: object = {}) =>
    open('/randevularim', { 'GET /api/v1/me/reservations': { upcoming, past }, ...extra })

  it('guides a member without reservations', async () => {
    openWith([])

    const upcoming = await card('Yaklaşan randevular')
    expect(upcoming.getByText('Yaklaşan randevunuz yok')).toBeInTheDocument()
    expect(upcoming.getByRole('link', { name: 'Randevu Al' })).toHaveAttribute(
      'href',
      '/randevularim/yeni',
    )
    expect(screen.getByText('Geçmiş randevunuz yok')).toBeInTheDocument()
    const qr = within(screen.getByRole('navigation', { name: 'QR ile giriş' }))
    expect(qr.getAllByRole('link').map((link) => link.getAttribute('href'))).toEqual([
      '/qr-okut',
      '/qr-olustur',
    ])
  })

  it('shows time, status, reason and equipment', async () => {
    openWith(
      [
        booking({
          equipment: [
            { equipment_name: 'Raket', requested_qty: 4, approved_qty: 3, status: 'ATANDI' },
            { equipment_name: 'Top', requested_qty: 2, approved_qty: null, status: 'BEKLIYOR' },
          ],
        }),
      ],
      [
        booking({
          reservation_id: 5,
          status: 'ERTELENDI',
          status_reason: 'Yoğun yağış',
          can_cancel: false,
        }),
      ],
    )

    const upcoming = await card('Yaklaşan randevular')
    expect(upcoming.getByText('05.01.2027 18:00–19:00')).toBeInTheDocument()
    expect(upcoming.getByText('Aktif')).toBeInTheDocument()
    expect(
      upcoming.getByText('Ekipman: 3 × Raket (Atandı), 2 × Top (Bekliyor)'),
    ).toBeInTheDocument()
    const past = await card('Geçmiş randevular')
    expect(past.getByText('Ertelendi')).toBeInTheDocument()
    expect(past.getByText('Yoğun yağış')).toBeInTheDocument()
    expect(past.queryByRole('button')).not.toBeInTheDocument()
  })

  it.each([
    [
      'free',
      inHours(2),
      /iade edilir/,
      true,
      'Randevunuz iptal edildi, saat hakkınız iade edildi.',
    ],
    [
      'no-package',
      inHours(2),
      /saat hakkı kullanıldıysa iade edilir/i,
      false,
      'Randevunuz iptal edildi.',
    ],
    ['late', inHours(-2), /iade edilmez/, false, 'Randevunuz iptal edildi.'],
  ])('asks before a %s cancel', async (_name, until, consequence, credit_returned, message) => {
    let rows = [booking({ free_cancel_until: until })]
    const mock = open('/randevularim', {
      'GET /api/v1/me/reservations': () => ({ upcoming: rows, past: [] }),
      'POST /api/v1/me/reservations/:id/cancel': () => {
        rows = []
        return { credit_returned }
      },
    })

    await userEvent.click(await screen.findByRole('button', { name: /iptal et/ }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Randevu iptal edilsin mi?' }))
    expect(dialog.getByText(consequence)).toBeInTheDocument()
    expect(mock.calls.some((call) => call.method === 'POST')).toBe(false)
    await userEvent.click(dialog.getByRole('button', { name: 'Randevuyu İptal Et' }))

    expect(await screen.findByText(message)).toBeInTheDocument()
    expect(mock.calls.find((call) => call.method === 'POST')?.path).toBe(
      '/api/v1/me/reservations/7/cancel',
    )
    expect(await screen.findByText('Yaklaşan randevunuz yok')).toBeInTheDocument()
  })

  it('shows why a cancel was refused', async () => {
    openWith([booking()], [], {
      'POST /api/v1/me/reservations/:id/cancel': apiError(409, 'CONFLICT', 'Randevu başladı.'),
    })

    await userEvent.click(await screen.findByRole('button', { name: /iptal et/ }))
    await userEvent.click(await screen.findByRole('button', { name: 'Randevuyu İptal Et' }))

    expect(await screen.findByText('Randevu başladı.')).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
  })

  it('has a page for "Randevu Al"', async () => {
    open('/randevularim/yeni', {})

    expect(await screen.findByRole('heading', { level: 1, name: 'Randevu Al' })).toBeInTheDocument()
  })
})

describe('Aboneliğim', () => {
  const openWith = (subscriptions: MySubscription[], makeup_hours = 0) =>
    open('/aboneligim', { 'GET /api/v1/me/subscriptions': { subscriptions, makeup_hours } })

  it('guides a member without a subscription', async () => {
    openWith([])

    expect(await screen.findByText('Aktif aboneliğiniz yok')).toBeInTheDocument()
    expect(screen.getByText('0 saat')).toBeInTheDocument()
  })

  it('shows a package with its hours, make-up right and payment', async () => {
    openWith([subscription()], 2)

    const info = await card('Paket Abonelik')
    expect(info.getByText('3 / 8 saat')).toBeInTheDocument()
    expect(info.getByText('31.01.2027')).toBeInTheDocument()
    expect(info.getByText('Ödeme bekleniyor')).toBeInTheDocument()
    expect(screen.getByText('2 saat')).toBeInTheDocument()
    expect(info.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows the slot of a fixed-hour subscription', async () => {
    openWith([
      subscription({
        subscription_type: 'SABIT_SAAT',
        facility_name: 'Halı Saha 2',
        fixed_weekday: 1,
        fixed_start_time: '21:00:00',
        package_hours: null,
        remaining_hours: null,
        payment_status: 'ODENDI',
      }),
    ])

    const info = await card('Sabit Saat Abonelik')
    expect(info.getByText('Her Salı 21:00')).toBeInTheDocument()
    expect(info.getByText('Halı Saha 2')).toBeInTheDocument()
    expect(info.getByText('Ödendi')).toBeInTheDocument()
    expect(info.queryByText('Kalan saat hakkı')).not.toBeInTheDocument()
  })

  it.each([
    [{ days_left: 5 }, 'Aboneliğinizin bitmesine 5 gün kaldı'],
    [{ days_left: 0 }, 'Aboneliğiniz bugün bitiyor'],
    [{ days_left: -2 }, 'Aboneliğinizin süresi bitti'],
    [{ days_left: -2, renewal_requested: true }, 'Yenileme talebiniz alındı'],
  ])('renewal info for %o', async (values, text) => {
    openWith([subscription(values)])

    expect(await screen.findByText(text)).toBeInTheDocument()
    const offered = screen.queryByRole('button', { name: 'Aboneliği Yenile' }) !== null
    expect(offered).toBe(!('renewal_requested' in values))
  })

  it('does not offer the renewal before the last 5 days', async () => {
    openWith([subscription({ days_left: 6 })])

    await card('Paket Abonelik')
    expect(screen.queryByRole('button', { name: 'Aboneliği Yenile' })).not.toBeInTheDocument()
  })

  it('requests the renewal and shows the new period', async () => {
    let requested = false
    const mock = open('/aboneligim', {
      'GET /api/v1/me/subscriptions': () => ({
        subscriptions: [
          subscription({ days_left: 3, renewal_requested: requested }),
          ...(requested
            ? [
                subscription({
                  subscription_id: 2,
                  starts_on: '2027-02-01',
                  days_left: 33,
                  has_started: false,
                }),
              ]
            : []),
        ],
        makeup_hours: 0,
      }),
      'POST /api/v1/subscriptions/1/renewal': () => {
        requested = true
        return { subscription_id: 2, starts_on: '2027-02-01', ends_on: '2027-03-03' }
      },
    })
    await userEvent.click(await screen.findByRole('button', { name: 'Aboneliği Yenile' }))
    const dialog = screen.getByRole('dialog', { name: 'Aboneliğiniz yenilensin mi?' })
    expect(dialog).toHaveTextContent('Yeni dönem: 01.02.2027 – 03.03.2027')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Aboneliği Yenile' }))

    expect(await screen.findByText('Yenileme talebiniz alındı')).toBeInTheDocument()
    expect(screen.getByText('01.02.2027')).toBeInTheDocument()
    expect(screen.getByText('Sonraki dönem')).toBeInTheDocument()
    expect(screen.getByText('01.02.2027 tarihinde başlar.')).toBeInTheDocument()
    expect(mock.calls.filter((call) => call.method === 'POST')).toHaveLength(1)
  })
})

describe('Bildirimlerim', () => {
  it('lists the notifications and marks them all read', async () => {
    let is_read = false
    const mock = open('/bildirimlerim', {
      'GET /api/v1/notifications': () => ({
        items: [
          {
            source: 'notification',
            id: 5,
            alert_type: null,
            title: 'Randevunuz ertelendi',
            message: 'Yeni saat 19.00.',
            entity_type: 'reservation',
            entity_id: 7,
            is_read,
            created_at: '2027-01-02T09:00:00Z',
          },
        ],
        unread_count: is_read ? 0 : 1,
      }),
      'PATCH /api/v1/notifications/read-all': () => {
        is_read = true
        return jsonResponse(null, 204)
      },
    })

    const list = await card('1 okunmamış bildirim')
    expect(list.getByText('Yeni saat 19.00.')).toBeInTheDocument()
    await userEvent.click(list.getByRole('button', { name: 'Tümünü okundu yap' }))

    expect(await screen.findByRole('heading', { name: 'Tüm bildirimler' })).toBeInTheDocument()
    expect(mock.calls.filter((call) => call.method === 'PATCH')).toHaveLength(1)
  })

  it('guides a member without notifications', async () => {
    open('/bildirimlerim', {})

    expect(await screen.findByText('Bildirim yok')).toBeInTheDocument()
  })
})
