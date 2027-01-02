/**
 * Container tests: SubscriptionsPage with react-query and the real endpoint paths, answered by
 * mockApi (fetch is replaced). The page is not routed yet, so it is rendered directly with the
 * app's providers. Isolated tests, not end-to-end browser tests.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import { apiError, jsonResponse, mockApi } from '../../test/api-mock'
import { AuthContext } from '../../shared/hooks/useAuth'
import { ToastProvider } from '../../shared/ui/Toast'
import { SubscriptionsPage } from './SubscriptionsPage'
import { detail, listItem, page, plan, signedInAs } from './test-data'

function member(user_id: number, full_name: string, is_active = true) {
  return {
    user_id,
    full_name,
    email: `${user_id}@test.local`,
    role: { role_id: 4, role_name: 'UYE' },
    is_active,
    locked_until: null,
    created_at: '2027-01-01T08:00:00Z',
    phone: '05320000000',
    person_id: user_id,
  }
}

const memberInfo = {
  user_id: 9,
  full_name: 'Elif Şahin',
  email: '9@test.local',
  phone: '05320000000',
  is_active: true,
  has_overdue_assignment: false,
  has_open_assignment_exception: false,
  subscriptions: [],
  makeup_hours: 0,
}

function open(routes: Parameters<typeof mockApi>[0]) {
  const api = mockApi({
    'GET /api/v1/subscription-plans': [
      plan({ name: 'Paket 8 Saat', subscription_type: 'PAKET', package_hours: 8 }),
    ],
    'GET /api/v1/subscription-plans/:id/quote': ({ query }) => ({
      starts_on: query.get('starts_on'),
      ends_on: '2027-02-03',
      days: 31,
      list_price: '1000.00',
    }),
    'GET /api/v1/subscription-history': page([]),
    ...routes,
  })
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <MemoryRouter>
          <AuthContext value={signedInAs('YONETICI')}>
            <SubscriptionsPage />
          </AuthContext>
        </MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )
  return api
}

describe('SubscriptionsPage (container)', () => {
  it('loads the list and sends the filters to GET /subscriptions', async () => {
    const api = open({
      'GET /api/v1/subscriptions': ({ query }) =>
        query.get('subscription_type') === 'PAKET'
          ? page([listItem({ subscription_id: 2, member_name: 'Can Demir' })])
          : page([listItem()]),
    })

    expect(await screen.findByText('Elif Şahin')).toBeInTheDocument()
    expect(api.calls[0].query.get('page')).toBe('1')
    expect(api.calls[0].query.has('subscription_type')).toBe(false)

    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Abonelik türü' }), 'PAKET')

    expect(await screen.findByText('Can Demir')).toBeInTheDocument()
    const last = api.calls.at(-1)!
    expect(last.query.get('subscription_type')).toBe('PAKET')
    expect(last.query.get('page_size')).toBe('20')
  })

  it('filters by payment status and marks an old one without a price as paid (P3-L2)', async () => {
    let paid = false
    const api = open({
      'GET /api/v1/subscriptions': page([listItem({ subscription_id: 5 })]),
      'GET /api/v1/subscriptions/:id': () =>
        detail({
          subscription_id: 5,
          plan_name: null,
          price: null,
          payment_status: paid ? 'ODENDI' : 'ODEME_BEKLENIYOR',
          paid_at: paid ? '2027-01-05T09:30:00Z' : null,
          paid_marked_by_name: paid ? 'Ayşe Yılmaz' : null,
        }),
      'POST /api/v1/subscriptions/:id/mark-paid': () => {
        paid = true
        return jsonResponse({
          subscription_id: 5,
          payment_status: 'ODENDI',
          paid_at: '2027-01-05T09:30:00Z',
          paid_marked_by: 1,
        })
      },
    })

    expect(await screen.findByText('Elif Şahin')).toBeInTheDocument()
    await userEvent.selectOptions(
      screen.getByRole('combobox', { name: 'Ödeme durumu' }),
      'ODEME_BEKLENIYOR',
    )
    expect(api.calls.at(-1)!.query.get('payment_status')).toBe('ODEME_BEKLENIYOR')

    await userEvent.click(
      await screen.findByRole('button', { name: 'Elif Şahin: abonelik ayrıntısı' }),
    )
    await userEvent.click(
      await screen.findByRole('button', { name: 'Elif Şahin: Ödendi Olarak İşaretle' }),
    )
    const dialog = screen.getByRole('dialog', { name: 'Ödeme alındı olarak kaydedilsin mi?' })
    expect(dialog).toHaveTextContent('Paket, 04.01.2027 – 03.02.2027')
    await userEvent.click(within(dialog).getByRole('button', { name: /Ödendi Olarak İşaretle/ }))

    expect(await screen.findByText('Ödeme kaydedildi: Elif Şahin.')).toBeInTheDocument()
    expect(api.calls.some((call) => call.path === '/api/v1/subscriptions/5/mark-paid')).toBe(true)
    // the detail is loaded again and the action is gone
    expect(await screen.findByText('Ayşe Yılmaz, 05.01.2027 12:30')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Ödendi Olarak İşaretle/ })).toBeNull()
  })

  it("shows the server's message and retries", async () => {
    let fail = true
    open({
      'GET /api/v1/subscriptions': () =>
        fail ? apiError(500, 'INTERNAL_ERROR', 'Beklenmeyen bir hata oluştu.') : page([listItem()]),
    })

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Beklenmeyen bir hata oluştu.')
    fail = false
    await userEvent.click(within(alert).getByRole('button', { name: 'Tekrar Dene' }))
    expect(await screen.findByText('Elif Şahin')).toBeInTheDocument()
  })

  it('opens the detail with its movements and goes back', async () => {
    const api = open({
      'GET /api/v1/subscriptions': page([listItem({ subscription_id: 7 })]),
      'GET /api/v1/subscriptions/:id': ({ params }) =>
        detail({ subscription_id: Number(params.id) }),
    })

    await userEvent.click(
      await screen.findByRole('button', { name: 'Elif Şahin: abonelik ayrıntısı' }),
    )

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Abonelik Ayrıntısı' }),
    ).toBeInTheDocument()
    expect(await screen.findByText('Randevuda kullanıldı')).toBeInTheDocument()
    expect(api.calls.map((call) => call.path)).toContain('/api/v1/subscriptions/7')

    await userEvent.click(screen.getByRole('button', { name: 'Listeye Dön' }))
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Abonelikler' }),
    ).toBeInTheDocument()
  })

  it('creates a package subscription through POST /subscriptions', async () => {
    let listed = [listItem()]
    const api = open({
      'GET /api/v1/subscriptions': () => page(listed),
      'GET /api/v1/members': page([member(9, 'Elif Şahin')]),
      'GET /api/v1/reservations/areas': [],
      'GET /api/v1/reservations/members/:id': memberInfo,
      'POST /api/v1/subscriptions': ({ body }) => {
        const saved = detail({ subscription_id: 2, member_name: 'Elif Şahin' })
        listed = [...listed, listItem({ subscription_id: 2, member_name: 'Elif Yeni' })]
        return jsonResponse({ ...saved, ...(body as object) }, 201)
      },
    })
    await screen.findByText('Elif Şahin')

    await userEvent.click(screen.getByRole('button', { name: 'Yeni Abonelik' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Yeni Abonelik' }))
    await userEvent.type(dialog.getByRole('combobox', { name: 'Üye' }), 'Elif')
    const option = await screen.findByRole('option', { name: /Elif Şahin/ })
    // Passive accounts are not offered: only the active ones are asked for.
    const searched = api.calls.find((call) => call.path === '/api/v1/members')
    expect(searched?.query.get('is_active')).toBe('true')
    await userEvent.click(option)
    await userEvent.click(await dialog.findByRole('radio', { name: /Paket 8 Saat/ }))
    await userEvent.clear(dialog.getByLabelText('Başlangıç tarihi'))
    await userEvent.type(dialog.getByLabelText('Başlangıç tarihi'), '04.01.2027')
    await waitFor(() => expect(dialog.getByLabelText('Bitiş tarihi')).toHaveValue('03.02.2027'))
    await userEvent.click(screen.getByRole('button', { name: 'Aboneliği Oluştur' }))

    expect(await screen.findByText('Abonelik tanımlandı: Elif Şahin.')).toBeInTheDocument()
    const post = api.calls.find((call) => call.method === 'POST')!
    expect(post.body).toEqual({
      member_user_id: 9,
      plan_id: 1,
      subscription_type: 'PAKET',
      starts_on: '2027-01-04',
      ends_on: '2027-02-03',
      package_hours: 8,
    })
    expect(screen.queryByRole('dialog', { name: 'Yeni Abonelik' })).not.toBeInTheDocument()
    expect(await screen.findByText('Elif Yeni')).toBeInTheDocument() // the list was refreshed
  })

  it("shows the server's field error in the form and keeps it open", async () => {
    open({
      'GET /api/v1/subscriptions': page([]),
      'GET /api/v1/members': page([member(9, 'Elif Şahin')]),
      'GET /api/v1/reservations/areas': [],
      'GET /api/v1/reservations/members/:id': memberInfo,
      'POST /api/v1/subscriptions': apiError(
        400,
        'VALIDATION_ERROR',
        'Girilen bilgiler geçersiz.',
        {
          details: { fields: { member_user_id: 'Pasif üye hesabına abonelik tanımlanamaz.' } },
        },
      ),
    })

    await userEvent.click(await screen.findByRole('button', { name: 'Yeni Abonelik' }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Yeni Abonelik' }))
    await userEvent.type(dialog.getByRole('combobox', { name: 'Üye' }), 'Elif')
    await userEvent.click(await screen.findByRole('option', { name: /Elif Şahin/ }))
    await userEvent.click(await dialog.findByRole('radio', { name: /Paket 8 Saat/ }))
    await userEvent.clear(dialog.getByLabelText('Başlangıç tarihi'))
    await userEvent.type(dialog.getByLabelText('Başlangıç tarihi'), '04.01.2027')
    await waitFor(() => expect(dialog.getByLabelText('Bitiş tarihi')).toHaveValue('03.02.2027'))
    await userEvent.click(screen.getByRole('button', { name: 'Aboneliği Oluştur' }))

    expect(await dialog.findByText('Pasif üye hesabına abonelik tanımlanamaz.')).toBeVisible()
    expect(screen.getByRole('dialog', { name: 'Yeni Abonelik' })).toBeInTheDocument()
  })
})
