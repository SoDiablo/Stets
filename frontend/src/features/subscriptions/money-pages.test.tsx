/** #175: Abonelik Planları, Ödemeler, and price, payment, notes and closing in Abonelik Ayrıntısı.
 * The real pages with the network answered by mockApi. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { addDays, todayIso } from '../../shared/format'
import { AuthContext } from '../../shared/hooks/useAuth'
import type { RoleName } from '../../shared/labels/tr'
import { ToastProvider } from '../../shared/ui/Toast'
import { apiError, mockApi, type RouteHandler } from '../../test/api-mock'
import type { PaymentOverview } from './payment-api'
import { PaymentsPage } from './PaymentsPage'
import { PlansPage } from './PlansPage'
import { canRenew } from './renewal-api'
import { SubscriptionsPage } from './SubscriptionsPage'
import { detail, page, payment, plan, signedInAs } from './test-data'

function show(
  ui: ReactElement,
  routes: Record<string, unknown>,
  { role = 'YONETICI', url = '/' }: { role?: RoleName; url?: string } = {},
) {
  const api = mockApi({
    'GET /api/v1/subscription-history': page([]),
    'GET /api/v1/subscription-payments/summary': {
      collected_today: '500.00',
      collected_month: '2400.00',
      outstanding_total: '1950.00',
      late_count: 1,
    },
    'GET /api/v1/subscription-plans': [plan()],
    ...routes,
  } as unknown as Record<string, RouteHandler>)
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <ToastProvider>
        <MemoryRouter initialEntries={[url]}>
          <AuthContext value={signedInAs(role)}>{ui}</AuthContext>
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )
  const sent = (method: string) => api.calls.filter((call) => call.method === method)
  return { api, sent }
}
const click = (name: string | RegExp) => userEvent.click(screen.getByRole('button', { name }))

describe('Abonelik Planları', () => {
  const plans = [
    plan(),
    plan({
      plan_id: 2,
      name: 'Yaz Kampanyası',
      availability_kind: 'BIR_AY',
      available_from: '2026-06-01',
      available_until: '2026-06-30',
      is_offered: false,
    }),
    plan({ plan_id: 3, name: 'Eski Plan', is_active: false, is_offered: false }),
  ]
  const routes = {
    'GET /api/v1/subscription-plans': plans,
    'PATCH /api/v1/subscription-plans/order': plans,
    'PATCH /api/v1/subscription-plans/:id': plans[0],
    'POST /api/v1/subscription-plans': plans[0],
  }

  it('shows every card with its state; passive plans on request; a used plan has no Sil', async () => {
    show(<PlansPage />, routes)

    const campaign = within(await screen.findByRole('article', { name: 'Yaz Kampanyası' }))
    expect(campaign.getByText('Süresi doldu')).toBeVisible()
    expect(campaign.getByText('01.06.2026 – 30.06.2026')).toBeVisible()
    expect(screen.queryByRole('article', { name: 'Eski Plan' })).toBeNull()
    await userEvent.click(screen.getByLabelText('Pasifleri göster'))
    const old = within(screen.getByRole('article', { name: 'Eski Plan' }))
    expect(old.getByText('Pasif')).toBeVisible()
    expect(old.getByRole('button', { name: 'Aktif Et' })).toBeVisible()
    expect(screen.queryByRole('button', { name: /Sil/ })).toBeNull()
  })

  it('changes the price, sends only what a plan may change, and reorders', async () => {
    const { sent } = show(<PlansPage />, routes)
    const first = within(await screen.findByRole('article', { name: 'Sınırsız Aylık' }))

    await userEvent.click(first.getByRole('button', { name: 'Düzenle' }))
    const price = screen.getByLabelText('Fiyat (TL)')
    expect(price).toHaveValue('1000')
    await userEvent.clear(price)
    await userEvent.type(price, '1.200,50')
    await click('Planı Kaydet')
    await waitFor(() => expect(sent('PATCH')).toHaveLength(1))
    expect(sent('PATCH')[0].body).toMatchObject({ name: 'Sınırsız Aylık', price: '1200.50' })
    expect(sent('PATCH')[0].body).not.toHaveProperty('subscription_type')

    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(first.getByRole('button', { name: /öne al/ })).toBeDisabled()
    await userEvent.click(first.getByRole('button', { name: /sona doğru al/ }))
    await waitFor(() => expect(sent('PATCH')).toHaveLength(2))
    expect(sent('PATCH')[1].body).toEqual({ plan_ids: [2, 1, 3] })
  })

  it('adds a package with an offer period after checking the fields', async () => {
    const { sent } = show(<PlansPage />, routes)
    await userEvent.click(await screen.findByRole('button', { name: 'Yeni Plan' }))
    await userEvent.type(screen.getByLabelText('Plan adı'), 'Paket 4 Saat')
    await userEvent.selectOptions(screen.getByLabelText('Abonelik türü'), 'PAKET')
    await userEvent.selectOptions(screen.getByLabelText('Sunulma süresi'), 'TARIH_ARALIGI')
    await click('Planı Kaydet')
    expect(screen.getByText('Bitiş tarihi seçin.')).toBeVisible()
    expect(screen.getByText(/Saat hakkı 1 veya/)).toBeVisible()
    expect(sent('POST')).toEqual([])

    await userEvent.type(screen.getByLabelText('Aylık saat hakkı'), '4')
    await userEvent.type(screen.getByLabelText('Fiyat (TL)'), '350')
    await userEvent.clear(screen.getByLabelText('Sunulmaya başlama'))
    await userEvent.type(screen.getByLabelText('Sunulmaya başlama'), '01.02.2027')
    await userEvent.type(screen.getByLabelText('Son gün'), '15.02.2027')
    await click('Planı Kaydet')
    await waitFor(() => expect(sent('POST')).toHaveLength(1))
    expect(sent('POST')[0].body).toEqual({
      name: 'Paket 4 Saat',
      subscription_type: 'PAKET',
      duration_kind: 'AYLIK',
      package_hours: 4,
      price: '350',
      description: null,
      availability_kind: 'TARIH_ARALIGI',
      available_from: '2027-02-01',
      available_until: '2027-02-15',
    })
  })
})

function overview(overrides: Partial<PaymentOverview> = {}): PaymentOverview {
  return {
    subscription_id: 5,
    member_user_id: 9,
    member_name: 'Elif Şahin',
    member_phone: '05320000000',
    member_email: 'elif@test.local',
    subscription_type: 'SINIRSIZ',
    starts_on: '2027-01-04',
    ends_on: '2027-02-03',
    status: 'AKTIF',
    plan_id: 1,
    plan_name: 'Sınırsız Aylık',
    list_price: '1000.00',
    discount_percent: '10.00',
    custom_price: null,
    price: '900.00',
    paid_total: '400.00',
    remaining_amount: '500.00',
    payment_state: 'GECIKTI',
    days_since_start: 6,
    days_late: 3,
    last_paid_at: '2027-01-05T09:30:00Z',
    last_method: 'KART',
    ...overrides,
  }
}
const PARTLY = detail({
  subscription_id: 5,
  price: '900.00',
  paid_total: '400.00',
  remaining_amount: '500.00',
  payment_state: 'KISMI',
  payments: [payment({ amount: '400.00', net_amount: '400.00', method: 'KART' })],
  member_last_method: 'KART',
})

describe('Ödemeler', () => {
  const routes = {
    'GET /api/v1/subscription-payments': page([overview()]),
    'GET /api/v1/subscriptions/:id': PARTLY,
    'POST /api/v1/subscriptions/:id/payments': PARTLY,
    'POST /api/v1/subscriptions/:id/payments/:payment/correction': PARTLY,
  }
  afterEach(() => vi.useRealTimers())

  it('opens with the filter of the dashboard card and shows totals and late days', async () => {
    const { api } = show(<PaymentsPage />, routes, { url: '/odemeler?durum=ODENMEDI' })

    const row = within((await screen.findByText('Elif Şahin')).closest('tr') as HTMLElement)
    expect(row.getByText('3 gün gecikti')).toBeVisible()
    expect(row.getByText('900,00 TL')).toBeVisible()
    expect(row.getByText('05.01.2027 12:30')).toBeVisible()
    expect(row.getByRole('link', { name: /aboneliği aç/ })).toHaveAttribute(
      'href',
      '/abonelikler?kayit=5',
    )
    expect(screen.getByText('1.950,00 TL')).toBeVisible()
    expect(screen.getByText(/Son güncelleme: \d\d:\d\d:\d\d/)).toBeVisible()
    const list = api.calls.find((call) => call.path.endsWith('/subscription-payments'))
    expect(list?.query.get('state')).toBe('ODENMEDI')
  })

  it('records a payment with everything filled in, and refuses more than the rest', async () => {
    const { api, sent } = show(<PaymentsPage />, routes)
    await userEvent.click(await screen.findByRole('button', { name: 'Elif Şahin: ödeme kaydet' }))

    const amount = await screen.findByLabelText('Tutar (TL)')
    expect(amount).toHaveValue('500')
    expect(screen.getByLabelText('Yöntem')).toHaveValue('KART')
    await userEvent.clear(amount)
    await userEvent.type(amount, '600')
    await click('Ödemeyi Kaydet')
    expect(screen.getByText('Kalan tutardan fazla olamaz: 500,00 TL.')).toBeVisible()
    expect(sent('POST')).toEqual([])

    await userEvent.clear(amount)
    await userEvent.type(amount, '250,50')
    const before = api.calls.length
    await click('Ödemeyi Kaydet')
    expect(await screen.findByText('Ödeme kaydedildi: Elif Şahin.')).toBeVisible()
    // The time was not touched, so the server takes its own "now".
    expect(sent('POST')[0].body).toEqual({ amount: '250.50', method: 'KART' })
    await waitFor(() => {
      const after = api.calls.slice(before).map((call) => call.path)
      expect(after).toContain('/api/v1/subscription-payments')
      expect(after).toContain('/api/v1/subscription-payments/summary')
    })
  })

  it('corrects only as Yönetici, with a reason', async () => {
    const { sent } = show(<PaymentsPage />, routes)
    await userEvent.click(await screen.findByRole('button', { name: 'Elif Şahin: ödemeyi düzelt' }))
    await userEvent.type(await screen.findByLabelText('Gerçekte alınan tutar (TL)'), '300')
    await click('Düzeltmeyi Kaydet')
    expect(screen.getByText('Gerekçe zorunludur.')).toBeVisible()
    await userEvent.type(screen.getByLabelText('Gerekçe'), 'Yanlış tutar')
    await click('Düzeltmeyi Kaydet')
    await waitFor(() => expect(sent('POST')).toHaveLength(1))
    expect(sent('POST')[0]).toMatchObject({
      path: '/api/v1/subscriptions/5/payments/1/correction',
      body: { correct_amount: '300', reason: 'Yanlış tutar' },
    })
  })

  it('offers no correction to Teknik Personel', async () => {
    show(<PaymentsPage />, routes, { role: 'TEKNIK_PERSONEL' })
    await screen.findByRole('button', { name: 'Elif Şahin: ödeme kaydet' })
    expect(screen.queryByRole('button', { name: /düzelt/ })).toBeNull()
  })

  it('reads the list again every 30 seconds', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const { api } = show(<PaymentsPage />, routes)
    await screen.findByText('Elif Şahin')
    const count = () =>
      api.calls.filter((call) => call.path.endsWith('/subscription-payments')).length
    const before = count()
    await vi.advanceTimersByTimeAsync(30_500)
    await waitFor(() => expect(count()).toBe(before + 1))
  })
})

describe('Abonelik Ayrıntısı', () => {
  const routes = {
    'GET /api/v1/subscriptions/:id': PARTLY,
    'PATCH /api/v1/subscriptions/:id/price': PARTLY,
    'POST /api/v1/subscriptions/:id/notes': PARTLY,
    'POST /api/v1/subscriptions/:id/close': PARTLY,
  }
  const url = '/abonelikler?kayit=5'

  it('sends only the price that was changed: the renewal', async () => {
    const { sent } = show(<SubscriptionsPage />, routes, { url })
    await userEvent.click(await screen.findByRole('button', { name: 'Aboneliği Düzenle' }))
    const renewal = within(screen.getByRole('group', { name: /Yenileme fiyatı/ }))
    await userEvent.type(renewal.getByLabelText('İndirim (%)'), '15')
    expect(renewal.getByText('Ödenecek:', { exact: false })).toHaveTextContent(
      'Ödenecek: 850,00 TL',
    )
    await click('Fiyatı Kaydet')
    await waitFor(() => expect(sent('PATCH')).toHaveLength(1))
    expect(sent('PATCH')[0].body).toEqual({ renewal_discount_percent: '15', renewal_price: null })
  })

  it('shows why the server refused a price', async () => {
    const message = 'Fiyat, alınan ödemeden az olamaz.'
    show(
      <SubscriptionsPage />,
      {
        ...routes,
        'PATCH /api/v1/subscriptions/:id/price': apiError(409, 'CONFLICT', message),
      },
      { url },
    )
    await userEvent.click(await screen.findByRole('button', { name: 'Aboneliği Düzenle' }))
    const now = within(screen.getByRole('group', { name: /Bu dönemin fiyatı/ }))
    await userEvent.type(now.getByLabelText('Bu üyeye özel fiyat (TL)'), '100')
    await click('Fiyatı Kaydet')
    expect(await screen.findByText(message)).toBeVisible()
  })

  it('closes early only as Yönetici and only with a reason', async () => {
    const { sent } = show(<SubscriptionsPage />, routes, { url })
    await userEvent.click(await screen.findByRole('button', { name: 'Aboneliği Düzenle' }))
    await click('Aboneliği Sonlandır')
    const dialog = within(screen.getByRole('dialog', { name: 'Abonelik sonlandırılsın mı?' }))
    await userEvent.click(dialog.getByRole('button', { name: 'Aboneliği Sonlandır' }))
    expect(dialog.getByText('Gerekçe zorunludur.')).toBeVisible()
    await userEvent.type(dialog.getByLabelText('Gerekçe'), 'Üye taşındı')
    await userEvent.click(dialog.getByRole('button', { name: 'Aboneliği Sonlandır' }))
    await waitFor(() => expect(sent('POST')).toHaveLength(1))
    expect(sent('POST')[0]).toMatchObject({
      path: '/api/v1/subscriptions/5/close',
      body: { reason: 'Üye taşındı' },
    })
  })

  it('Teknik Personel sees neither closing nor corrections', async () => {
    show(<SubscriptionsPage />, routes, { url, role: 'TEKNIK_PERSONEL' })
    await userEvent.click(await screen.findByRole('button', { name: 'Aboneliği Düzenle' }))
    expect(screen.queryByRole('button', { name: /Sonlandır|Düzelt$/ })).toBeNull()
    expect(
      within(screen.getByRole('dialog')).getByRole('button', { name: 'Ödeme Kaydet' }),
    ).toBeVisible()
  })

  it('adds a note and filters the history', async () => {
    const { api, sent } = show(<SubscriptionsPage />, routes, { url })
    await userEvent.type(await screen.findByLabelText('Yeni not'), 'Cuma öder.')
    await click('Not Ekle')
    await waitFor(() => expect(sent('POST')[0]?.body).toEqual({ note: 'Cuma öder.' }))
    await waitFor(() => expect(screen.getByLabelText('Yeni not')).toHaveValue(''))

    await userEvent.selectOptions(screen.getByLabelText('Geçmiş türü'), 'NOT')
    await waitFor(() => {
      const last = api.calls.filter((call) => call.path.endsWith('/subscription-history')).at(-1)
      expect(last?.query.get('kind')).toBe('NOT')
      expect(last?.query.get('subscription_id')).toBe('5')
    })
  })

  it('calls the first payment of a renewed period its confirmation', async () => {
    show(
      <SubscriptionsPage />,
      {
        ...routes,
        'GET /api/v1/subscriptions/:id': detail({ subscription_id: 5, renews_subscription_id: 2 }),
      },
      { url },
    )
    expect(
      await screen.findByRole('button', { name: 'Elif Şahin: Yenilemeyi Onayla' }),
    ).toBeVisible()
  })
})

describe('Yenile (staff)', () => {
  const url = '/?kayit=7'
  const today = todayIso()
  const due = detail({
    subscription_id: 7,
    subscription_type: 'SABIT_SAAT',
    starts_on: addDays(today, -26),
    ends_on: addDays(today, 3),
    grace_ends_on: addDays(today, 8),
  })

  it.each<RoleName>(['YONETICI', 'TEKNIK_PERSONEL'])(
    'renews after a confirmation and opens the new period (%s)',
    async (role) => {
      const { sent } = show(
        <SubscriptionsPage />,
        {
          'GET /api/v1/subscriptions/:id': ({ path }: { path: string }) =>
            path.endsWith('/8') ? detail({ subscription_id: 8, member_name: 'Yeni Dönem' }) : due,
          'POST /api/v1/subscriptions/7/renewal': { subscription_id: 8 },
        },
        { role, url },
      )

      await userEvent.click(await screen.findByRole('button', { name: 'Yenile' }))
      const dialog = within(screen.getByRole('dialog', { name: 'Abonelik yenilensin mi?' }))
      expect(dialog.getByText(/04.02.2027 – 05.03.2027/)).toBeVisible()
      expect(dialog.getByText(/bir tarih doluysa yenileme yapılmaz/)).toBeVisible()
      await userEvent.click(dialog.getByRole('button', { name: 'Yenile' }))

      expect(await screen.findByText(/^Yeni Dönem \(/)).toBeVisible()
      expect(sent('POST')).toHaveLength(1)
    },
  )

  it('shows the refusal in the dialog', async () => {
    show(
      <SubscriptionsPage />,
      {
        'GET /api/v1/subscriptions/:id': due,
        'POST /api/v1/subscriptions/7/renewal': apiError(409, 'CONFLICT', '12.02.2027 dolu.'),
      },
      { url },
    )
    await userEvent.click(await screen.findByRole('button', { name: 'Yenile' }))
    const dialog = within(screen.getByRole('dialog'))
    await userEvent.click(dialog.getByRole('button', { name: 'Yenile' }))

    expect(await dialog.findByText('12.02.2027 dolu.')).toBeVisible()
  })

  it('is offered from 5 days before the end until the last grace day, once', () => {
    expect(canRenew(due)).toBe(true)
    expect(canRenew(due, addDays(due.ends_on, -5))).toBe(true)
    expect(canRenew(due, addDays(due.ends_on, -6))).toBe(false)
    expect(canRenew(due, due.grace_ends_on)).toBe(true)
    expect(canRenew(due, addDays(due.grace_ends_on, 1))).toBe(false)
    expect(canRenew({ ...due, renewal_requested: true })).toBe(false)
    expect(canRenew({ ...due, status: 'KAPANDI' })).toBe(false)
  })
})
