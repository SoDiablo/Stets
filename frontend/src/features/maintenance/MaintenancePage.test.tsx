import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { addDays } from './plan-schema'
import { apiError, mockApi, type ApiCall, type RouteHandler } from '../../test/api-mock'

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
      facility_id: 2,
      name: 'Saha 2',
      facility_type: 'Futbol Sahası',
      surface_type: 'Hibrit Çim',
      location: null,
      capacity: 22,
      status: 'ACIK',
      area_type: 'HALI_SAHA',
    },
  ],
  total: 2,
  page: 1,
  page_size: 100,
}

const PLANS = {
  items: [
    {
      plan_id: 11,
      facility_id: 1,
      facility_name: 'Saha 1',
      maintenance_type: 'GUBRELEME',
      period_days: 21,
      last_date: '2026-10-25',
      next_date: '2026-11-15',
      is_active: true,
      due_state: 'BAKIM_GECIKTI',
    },
    {
      plan_id: 12,
      facility_id: 2,
      facility_name: 'Saha 2',
      maintenance_type: 'HAVALANDIRMA',
      period_days: 60,
      last_date: null,
      next_date: '2027-01-19',
      is_active: true,
      due_state: 'PLANLANDI',
    },
  ],
  total: 2,
  page: 1,
  page_size: 20,
}

function openMaintenance(role: Role = 'TEKNIK_PERSONEL', routes: Record<string, unknown> = {}) {
  const api = mockApi({
    'GET /api/v1/auth/me': {
      user_id: 3,
      full_name: 'Selin Öztürk',
      email: 'teknik@stets.local',
      role: { role_id: ROLE_IDS[role], role_name: role },
    },
    'GET /api/v1/facilities': FACILITIES,
    'GET /api/v1/maintenance-plans': PLANS,
    ...(routes as Record<string, RouteHandler>),
  })
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', '/bakim')
  render(<App />)
  return api
}

async function plansTable() {
  await screen.findByRole('heading', { level: 1, name: 'Bakım & Onarım' }, PAGE_LOAD)
  return screen.findByRole('table', { name: 'Bakım planları' })
}

describe('Bakım & Onarım → Bakım Planları (FR-27, FR-28)', () => {
  it('lists the plans with type, period, dates and the due badge', async () => {
    const api = openMaintenance()

    const table = await plansTable()
    const rows = within(table).getAllByRole('row').slice(1)
    expect(within(rows[0]).getByText('Saha 1')).toBeInTheDocument()
    expect(within(rows[0]).getByText('Gübreleme')).toBeInTheDocument()
    expect(within(rows[0]).getByText('21 gün')).toBeInTheDocument()
    expect(within(rows[0]).getByText('25.10.2026')).toBeInTheDocument()
    expect(within(rows[0]).getByText('15.11.2026')).toBeInTheDocument()
    expect(within(rows[0]).getByText(/gün gecikti/)).toBeInTheDocument()
    expect(within(rows[0]).getByText('Bakım Gecikti')).toBeInTheDocument()
    expect(within(rows[1]).getByText('—')).toBeInTheDocument() // no last date yet
    expect(within(rows[1]).getByText('Planlandı')).toBeInTheDocument()
    expect(
      await screen.findByText(/Kalan gün, planlanan sonraki bakım tarihine göre hesaplanır/),
    ).toBeInTheDocument()
    expect(
      within(rows[0]).getByRole('button', { name: 'Saha 1 Gübreleme: bakım kaydet' }),
    ).toHaveTextContent('Bakım Kaydı Ekle')
    // Active plans by default.
    const first = api.calls.find((call) => call.path === '/api/v1/maintenance-plans')
    expect(first?.query.get('is_active')).toBe('true')
  })

  it('filters by facility, type and active/passive', async () => {
    const api = openMaintenance()
    await plansTable()
    const first = api.calls.find((call) => call.path === '/api/v1/maintenance-plans')
    expect(first?.query.get('is_active')).toBe('true')

    await userEvent.selectOptions(screen.getByLabelText('Saha'), '2')
    await userEvent.selectOptions(screen.getByLabelText('Bakım türü'), 'SULAMA')
    await userEvent.click(screen.getByLabelText('Pasifleri göster'))

    await waitFor(() => {
      const last = api.calls.filter((call) => call.path === '/api/v1/maintenance-plans').at(-1)
      expect(last?.query.get('facility_id')).toBe('2')
      expect(last?.query.get('maintenance_type')).toBe('SULAMA')
      expect(last?.query.has('is_active')).toBe(false)
    })
  })

  it('Teknik Personel adds a plan; the next date is shown as last date + period', async () => {
    const api = openMaintenance('TEKNIK_PERSONEL', {
      'POST /api/v1/maintenance-plans': ({ body }: ApiCall) => ({
        ...PLANS.items[0],
        plan_id: 20,
        ...(body as object),
        next_date: '2026-11-15',
      }),
    })
    await plansTable()

    await userEvent.click(screen.getByRole('button', { name: 'Bakım Planı Ekle' }))
    const dialog = await screen.findByRole('dialog', { name: 'Bakım Planı Ekle' })
    await waitFor(() =>
      expect(within(dialog).getByRole('option', { name: 'Saha 1' })).toBeInTheDocument(),
    )
    await userEvent.selectOptions(within(dialog).getByLabelText('Saha'), '1')
    await userEvent.selectOptions(within(dialog).getByLabelText('Bakım türü'), 'GUBRELEME')
    await userEvent.type(within(dialog).getByLabelText('Periyot (gün)'), '21')
    await userEvent.type(within(dialog).getByLabelText('Son bakım tarihi'), '25.10.2026')

    expect(within(dialog).getByText('15.11.2026')).toBeInTheDocument()
    expect(within(dialog).queryByLabelText('İlk planlı bakım tarihi')).not.toBeInTheDocument()

    await userEvent.click(within(dialog).getByRole('button', { name: 'Planı Ekle' }))

    expect(
      await screen.findByText('Bakım planı eklendi: Saha 1, Gübreleme. Sonraki bakım: 15.11.2026.'),
    ).toBeInTheDocument()
    const post = api.calls.find((call) => call.method === 'POST')
    expect(post?.body).toEqual({
      facility_id: 1,
      maintenance_type: 'GUBRELEME',
      period_days: 21,
      last_date: '2026-10-25',
    })
  })

  it('without a last date the first planned date is required (BR-11 form check)', async () => {
    const api = openMaintenance()
    await plansTable()

    await userEvent.click(screen.getByRole('button', { name: 'Bakım Planı Ekle' }))
    const dialog = await screen.findByRole('dialog', { name: 'Bakım Planı Ekle' })
    await waitFor(() =>
      expect(within(dialog).getByRole('option', { name: 'Saha 1' })).toBeInTheDocument(),
    )
    await userEvent.selectOptions(within(dialog).getByLabelText('Saha'), '1')
    await userEvent.selectOptions(within(dialog).getByLabelText('Bakım türü'), 'BICME')
    await userEvent.type(within(dialog).getByLabelText('Periyot (gün)'), '366')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Planı Ekle' }))

    expect(
      await within(dialog).findByText('Periyot 1 ile 365 gün arasında olmalıdır.'),
    ).toBeInTheDocument()
    expect(
      within(dialog).getByText('Son bakım tarihi yoksa ilk planlı bakım tarihini girin.'),
    ).toBeInTheDocument()
    expect(api.calls.some((call) => call.method === 'POST')).toBe(false)
  })

  it('shows the server field message when the request is refused', async () => {
    openMaintenance('TEKNIK_PERSONEL', {
      'POST /api/v1/maintenance-plans': apiError(
        400,
        'VALIDATION_ERROR',
        'Girilen bilgiler geçersiz.',
        {
          details: { fields: { period_days: 'Sunucu: periyot geçersiz.' } },
        },
      ),
    })
    await plansTable()

    await userEvent.click(screen.getByRole('button', { name: 'Bakım Planı Ekle' }))
    const dialog = await screen.findByRole('dialog', { name: 'Bakım Planı Ekle' })
    await waitFor(() =>
      expect(within(dialog).getByRole('option', { name: 'Saha 1' })).toBeInTheDocument(),
    )
    await userEvent.selectOptions(within(dialog).getByLabelText('Saha'), '1')
    await userEvent.selectOptions(within(dialog).getByLabelText('Bakım türü'), 'BICME')
    await userEvent.type(within(dialog).getByLabelText('Periyot (gün)'), '7')
    await userEvent.type(within(dialog).getByLabelText('İlk planlı bakım tarihi'), '20.12.2026')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Planı Ekle' }))

    expect(await within(dialog).findByText('Sunucu: periyot geçersiz.')).toBeInTheDocument()
  })

  it('Pasife Al deactivates a plan (PATCH is_active=false)', async () => {
    const api = openMaintenance('TEKNIK_PERSONEL', {
      'PATCH /api/v1/maintenance-plans/:id': ({ params, body }: ApiCall) => ({
        ...PLANS.items.find((plan) => plan.plan_id === Number(params.id)),
        ...(body as object),
        due_state: null,
      }),
    })
    await plansTable()

    await userEvent.click(screen.getByRole('button', { name: 'Saha 1 Gübreleme: pasife al' }))

    expect(await screen.findByText('Plan pasife alındı: Saha 1, Gübreleme.')).toBeInTheDocument()
    const patch = api.calls.find((call) => call.method === 'PATCH')
    expect(patch).toMatchObject({
      path: '/api/v1/maintenance-plans/11',
      body: { is_active: false },
    })
  })

  it('changing the period previews and saves the recalculated date (FR-28)', async () => {
    const api = openMaintenance('TEKNIK_PERSONEL', {
      'PATCH /api/v1/maintenance-plans/:id': ({ body }: ApiCall) => ({
        ...PLANS.items[0],
        period_days: (body as { period_days: number }).period_days,
        next_date: '2026-12-09',
      }),
    })
    await plansTable()

    await userEvent.click(
      screen.getByRole('button', { name: 'Saha 1 Gübreleme: periyodu değiştir' }),
    )
    const dialog = await screen.findByRole('dialog', { name: 'Periyodu Değiştir' })
    const input = within(dialog).getByLabelText('Periyot (gün)')
    await userEvent.clear(input)
    await userEvent.type(input, '45')
    expect(within(dialog).getByText('09.12.2026')).toBeInTheDocument()
    await userEvent.click(within(dialog).getByRole('button', { name: 'Kaydet' }))

    expect(
      await screen.findByText('Periyot 45 gün olarak kaydedildi. Sonraki bakım: 09.12.2026.'),
    ).toBeInTheDocument()
    expect(api.calls.find((call) => call.method === 'PATCH')?.body).toEqual({ period_days: 45 })
  })

  it('the Yönetici reads only: no add, period or deactivate buttons', async () => {
    openMaintenance('YONETICI')
    await plansTable()

    expect(screen.queryByRole('button', { name: 'Bakım Planı Ekle' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /pasife al/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /periyodu değiştir/ })).not.toBeInTheDocument()
  })

  it('an empty list invites Teknik Personel to add a plan', async () => {
    openMaintenance('TEKNIK_PERSONEL', {
      'GET /api/v1/maintenance-plans': { items: [], total: 0, page: 1, page_size: 20 },
    })

    expect(await screen.findByText('Bakım planı yok', undefined, PAGE_LOAD)).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Bakım Planı Ekle' })).toHaveLength(2)
  })
})

describe('addDays (BR-11 formula in the form preview)', () => {
  it.each([
    ['2026-10-25', 21, '2026-11-15'],
    ['2026-12-20', 15, '2027-01-04'],
    ['2028-02-20', 10, '2028-03-01'],
    ['2027-02-20', 10, '2027-03-02'],
  ])('%s + %i days = %s', (last, period, next) => {
    expect(addDays(last, period)).toBe(next)
  })
})
