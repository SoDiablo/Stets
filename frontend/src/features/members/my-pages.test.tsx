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
    next_period: { starts_on: '2027-02-01', ends_on: '2027-03-03', price: '1000.00' },
    plan_id: 1,
    plan_name: 'Paket 8 Saat',
    list_price: '1000.00',
    discount_percent: '10.00',
    custom_price: null,
    price: '900.00',
    paid_total: '500.00',
    remaining_amount: '400.00',
    payment_state: 'KISMI',
    payments: [{ paid_at: '2027-01-02T09:00:00Z', amount: '500.00', method: 'NAKIT' }],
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
    open('/randevularim', {
      'GET /api/v1/me/reservations': { upcoming, past },
      'GET /api/v1/access/my-history': [],
      ...extra,
    })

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
      'GET /api/v1/access/my-history': [],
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

  it('shows the own entries and exits of the last 48 hours', async () => {
    const visit = {
      visit_id: 1,
      facility_name: 'Fitness',
      entered_at: '2027-01-05T15:02:00Z',
      entry_method: 'QR_OLUSTUR',
      exited_at: null,
      exit_method: null,
    }
    openWith([], [], {
      'GET /api/v1/access/my-history': [
        visit,
        { ...visit, visit_id: 2, exited_at: '2027-01-05T16:00:00Z', exit_method: 'PERSONEL' },
      ],
    })

    const history = await card('Giriş geçmişim')
    const [inside, left] = await history.findAllByRole('listitem')
    expect(inside).toHaveTextContent('Giriş: 05.01.2027 18:02 (QR Oluştur)')
    expect(inside).toHaveTextContent('İçeride')
    expect(left).toHaveTextContent('Çıkış: 05.01.2027 19:00 (Personel çıkışı)')
    expect(left).not.toHaveTextContent('İçeride')
  })

  it('tells when there was no entry in the last 48 hours', async () => {
    openWith([])

    expect(await screen.findByText('Son 48 saatte girişiniz yok')).toBeInTheDocument()
  })

  it('has a page for "Randevu Al"', async () => {
    open('/randevularim/yeni', {})

    expect(await screen.findByRole('heading', { level: 1, name: 'Randevu Al' })).toBeInTheDocument()
  })
})

const HISTORY = {
  items: [
    {
      at: '2027-01-02T09:00:00Z',
      kind: 'ODEME',
      text: 'Ödeme alındı: 500,00 TL (Nakit)',
      actor: null,
      subscription_id: 1,
      subscription_name: 'Paket 8 Saat',
    },
  ],
  total: 1,
  page: 1,
  page_size: 10,
}

describe('Aboneliğim', () => {
  const openWith = (subscriptions: MySubscription[], makeup_hours = 0) =>
    open('/aboneligim', {
      'GET /api/v1/me/subscriptions': { subscriptions, makeup_hours },
      'GET /api/v1/me/subscription-history': HISTORY,
    })

  it('guides a member without a subscription', async () => {
    openWith([])

    expect(await screen.findByText('Aktif aboneliğiniz yok')).toBeInTheDocument()
    expect(screen.getByText('0 saat')).toBeInTheDocument()
  })

  it('shows a package with its hours, make-up right and payment', async () => {
    openWith([subscription()], 2)

    const info = await card('Paket 8 Saat')
    expect(info.getByText('3 / 8 saat')).toBeInTheDocument()
    expect(info.getByText('31.01.2027')).toBeInTheDocument()
    expect(info.getByText('Kısmi ödendi')).toBeInTheDocument()
    expect(info.getByText('20 gün')).toBeInTheDocument()
    expect(info.getByText('İndirimli fiyat').nextSibling).toHaveTextContent(
      '900,00 TL1.000,00 TL yerine, %10 indirim',
    )
    expect(info.getByText('Kalan tutar').nextSibling).toHaveTextContent('400,00 TL')
    expect(info.getByText('Yenileme fiyatı').nextSibling).toHaveTextContent('1.000,00 TL')
    const [payment] = info.getAllByRole('listitem')
    expect(payment).toHaveTextContent('Nakit')
    expect(payment).toHaveTextContent('02.01.2027 12:00 · Paket 8 Saat, 01.01.2027 – 31.01.2027')
    expect(payment).toHaveTextContent('500,00 TL')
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
        plan_name: 'Sabit Saat (haftalık)',
        package_hours: null,
        remaining_hours: null,
        payment_status: 'ODENDI',
        payment_state: 'ODENDI',
      }),
    ])

    const info = await card('Sabit Saat (haftalık)')
    expect(info.getByText('Her Salı 21:00')).toBeInTheDocument()
    expect(info.getByText('Halı Saha 2')).toBeInTheDocument()
    expect(info.getByText('Ödendi')).toBeInTheDocument()
    expect(info.queryByText('Kalan saat hakkı')).not.toBeInTheDocument()
  })

  it.each([
    [{ days_left: 5 }, 'Aboneliğinizin bitmesine 5 gün kaldı'],
    [{ days_left: 0 }, 'Aboneliğiniz bugün bitiyor'],
    [{ days_left: -2 }, 'Aboneliğinizin süresi bitti'],
    [{ days_left: -2, renewal_requested: true }, 'Yeni döneminiz hazırlandı'],
  ])('renewal info for %o', async (values, text) => {
    openWith([subscription(values)])

    expect(await screen.findByText(text)).toBeInTheDocument()
    const offered = screen.queryByRole('button', { name: 'Aboneliği Yenile' }) !== null
    expect(offered).toBe(!('renewal_requested' in values))
  })

  it('counts the days of the grace period', async () => {
    openWith([subscription({ days_left: -2 })]) // the grace period ends 5 days after the end

    expect(await screen.findByText('Ek süre: 3 gün kaldı')).toBeInTheDocument()
  })

  it('shows the own history without a notes filter', async () => {
    openWith([subscription()])

    expect(await screen.findByText('Ödeme alındı: 500,00 TL (Nakit)')).toBeInTheDocument()
    const filter = within(screen.getByRole('combobox', { name: 'Geçmiş türü' }))
    expect(filter.getAllByRole('option').map((option) => option.textContent)).toEqual([
      'Tüm olaylar',
      'Ödemeler',
      'Saatler',
      'Değişiklikler',
    ])
  })

  it('does not offer the renewal before the last 5 days', async () => {
    openWith([subscription({ days_left: 6 })])

    await card('Paket 8 Saat')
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

    expect(await screen.findByText('Yeni döneminiz hazırlandı')).toBeInTheDocument()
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
