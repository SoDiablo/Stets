import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { apiError, mockApi } from '../../test/api-mock'

const PEOPLE = Array.from({ length: 24 }, (_, index) => ({
  person_id: index + 1,
  full_name: `Kişi ${index + 1}`,
  person_type: 'PERSONEL' as const,
  team_unit: null,
  phone: null,
  is_active: true,
}))

function baseRoutes() {
  return {
    'GET /api/v1/auth/me': {
      user_id: 1,
      full_name: 'Depo',
      email: 'depo@stets.local',
      role: { role_id: 2, role_name: 'DEPO_SORUMLUSU' },
    },
    'GET /api/v1/roles': [],
    'GET /api/v1/assignments': { items: [], total: 0, page: 1, page_size: 20 },
    'GET /api/v1/equipment': { items: [], total: 0, page: 1, page_size: 100 },
  }
}

describe('Assignments pagination (#45)', () => {
  it('requests page two and keeps all people available for assignment selection', async () => {
    const api = mockApi({
      ...baseRoutes(),
      'GET /api/v1/persons': ({ query }) => ({
        items: query.get('page') === '2' ? PEOPLE.slice(20) : PEOPLE.slice(0, 20),
        total: 24,
        page: Number(query.get('page') ?? 1),
        page_size: Number(query.get('page_size') ?? 20),
      }),
    })
    window.localStorage.setItem('stets.v1.hadSession', '1')
    window.history.replaceState(null, '', '/zimmet')
    render(<App />)

    await screen.findByRole('table', { name: 'Kişi listesi' })
    expect(
      api.calls.some(
        (call) => call.path === '/api/v1/persons' && call.query.get('page_size') === '100',
      ),
    ).toBe(true)
    await waitFor(() => expect(screen.getByRole('button', { name: 'Sayfa 2' })).toBeInTheDocument())
    await screen.getByRole('button', { name: 'Sayfa 2' }).click()
    await waitFor(() =>
      expect(
        api.calls.some(
          (call) =>
            call.path === '/api/v1/persons' &&
            call.query.get('page') === '2' &&
            call.query.get('page_size') === '20',
        ),
      ).toBe(true),
    )
  })
})

describe('Assignments person search (#46)', () => {
  it('keeps the selected assignment person when searching the table', async () => {
    const can = { ...PEOPLE[0], full_name: 'Can Kaya' }
    const sporcu = { ...PEOPLE[1], full_name: 'Sporcu 22' }
    mockApi({
      ...baseRoutes(),
      'GET /api/v1/persons': ({ query }) => ({
        items: query.get('q') === 'Sporcu 22' ? [sporcu] : [can, sporcu],
        total: query.get('q') === 'Sporcu 22' ? 1 : 2,
        page: 1,
        page_size: 20,
      }),
    })
    window.localStorage.setItem('stets.v1.hadSession', '1')
    window.history.replaceState(null, '', '/zimmet')
    render(<App />)
    await screen.findByRole('table', { name: 'Kişi listesi' })

    const assignmentPerson = screen.getByRole('combobox', { name: 'Kişi seçin' })
    await waitFor(() => expect(within(assignmentPerson).getByText('Can Kaya')).toBeInTheDocument())
    await userEvent.selectOptions(assignmentPerson, '1')
    await userEvent.type(screen.getByRole('textbox', { name: 'Kişi ara' }), 'Sporcu 22')
    await userEvent.keyboard('{Enter}')
    await waitFor(() => expect(within(assignmentPerson).getByText('Can Kaya')).toBeInTheDocument())
  })
})

describe('Person form validation (#67)', () => {
  it('shows a Turkish required error and does not call the API for an empty name', async () => {
    const api = mockApi({
      ...baseRoutes(),
      'GET /api/v1/persons': { items: [], total: 0, page: 1, page_size: 20 },
    })
    window.localStorage.setItem('stets.v1.hadSession', '1')
    window.history.replaceState(null, '', '/zimmet')
    render(<App />)

    await screen.findByRole('heading', { name: 'Kişiler' })
    await userEvent.click(screen.getByRole('button', { name: 'Kişi Ekle' }))

    expect(screen.getByText('Ad Soyad zorunludur.')).toBeInTheDocument()
    expect(api.calls.filter((call) => call.method === 'POST')).toHaveLength(0)
  })
})

describe('Person editing and filters (#52)', () => {
  it('prefills edit mode and saves changed fields with update', async () => {
    const person = { ...PEOPLE[0], full_name: 'Ayse Demir', team_unit: 'Depo', phone: '555' }
    const api = mockApi({
      ...baseRoutes(),
      'GET /api/v1/persons': { items: [person], total: 1, page: 1, page_size: 20 },
      'PATCH /api/v1/persons/1': person,
    })
    window.localStorage.setItem('stets.v1.hadSession', '1')
    window.history.replaceState(null, '', '/zimmet')
    render(<App />)

    await screen.findByRole('table', { name: 'Kişi listesi' })
    await userEvent.click(screen.getByRole('button', { name: 'Düzenle' }))
    expect(screen.getByRole('textbox', { name: 'Ad soyad' })).toHaveValue('Ayse Demir')
    await userEvent.clear(screen.getByRole('textbox', { name: 'Ad soyad' }))
    await userEvent.type(screen.getByRole('textbox', { name: 'Ad soyad' }), 'Ayse Kaya')
    await userEvent.click(screen.getByRole('button', { name: 'Değişiklikleri Kaydet' }))

    await waitFor(() => expect(api.calls.some((call) => call.method === 'PATCH')).toBe(true))
    expect(api.calls.find((call) => call.method === 'PATCH')?.body).toMatchObject({
      full_name: 'Ayse Kaya',
      person_type: 'PERSONEL',
      team_unit: 'Depo',
      phone: '555',
    })
  })

  it('shows the required edit error and does not call update for an empty name', async () => {
    const api = mockApi({
      ...baseRoutes(),
      'GET /api/v1/persons': { items: [PEOPLE[0]], total: 1, page: 1, page_size: 20 },
    })
    window.localStorage.setItem('stets.v1.hadSession', '1')
    window.history.replaceState(null, '', '/zimmet')
    render(<App />)

    await screen.findByRole('table', { name: 'Kişi listesi' })
    await userEvent.click(screen.getByRole('button', { name: 'Düzenle' }))
    await userEvent.clear(screen.getByRole('textbox', { name: 'Ad soyad' }))
    await userEvent.click(screen.getByRole('button', { name: 'Değişiklikleri Kaydet' }))

    expect(screen.getByText('Ad Soyad zorunludur.')).toBeInTheDocument()
    expect(api.calls.filter((call) => call.method === 'PATCH')).toHaveLength(0)
  })

  it('sends type and team filters and resets to page one', async () => {
    const api = mockApi({
      ...baseRoutes(),
      'GET /api/v1/persons': { items: PEOPLE.slice(0, 20), total: 24, page: 1, page_size: 20 },
    })
    window.localStorage.setItem('stets.v1.hadSession', '1')
    window.history.replaceState(null, '', '/zimmet')
    render(<App />)

    await screen.findByRole('table', { name: 'Kişi listesi' })
    await userEvent.selectOptions(
      screen.getByRole('combobox', { name: 'Filtre: Kişi türü' }),
      'SPORCU',
    )
    await userEvent.type(screen.getByRole('textbox', { name: 'Filtre: Takım / birim' }), 'A Takımı')

    await waitFor(() => {
      const requests = api.calls.filter((call) => call.path === '/api/v1/persons')
      expect(requests.some((call) => call.query.get('person_type') === 'SPORCU')).toBe(true)
      expect(requests.some((call) => call.query.get('team_unit') === 'A Takımı')).toBe(true)
      expect(requests.at(-1)?.query.get('page')).toBe('1')
    })
  })

  it('does not show person editing controls to a read-only role', async () => {
    mockApi({
      ...baseRoutes(),
      'GET /api/v1/auth/me': {
        user_id: 1,
        full_name: 'Yonetici',
        email: 'yonetici@stets.local',
        role: { role_id: 1, role_name: 'YONETICI' },
      },
      'GET /api/v1/persons': { items: [PEOPLE[0]], total: 1, page: 1, page_size: 20 },
    })
    window.localStorage.setItem('stets.v1.hadSession', '1')
    window.history.replaceState(null, '', '/zimmet')
    render(<App />)

    await screen.findByRole('table', { name: 'Kişi listesi' })
    expect(screen.queryByRole('button', { name: 'Düzenle' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Kişi Ekle' })).not.toBeInTheDocument()
  })
})

describe('Manager overdue exception (#84)', () => {
  it('shows BR-09 and the manager reason form after an overdue refusal', async () => {
    const api = mockApi({
      ...baseRoutes(),
      'GET /api/v1/auth/me': {
        user_id: 2,
        full_name: 'Yonetici',
        email: 'yonetici@stets.local',
        role: { role_id: 1, role_name: 'YONETICI' },
      },
      'GET /api/v1/persons': {
        items: [{ ...PEOPLE[0], full_name: 'Elif Sahin' }],
        total: 1,
        page: 1,
        page_size: 20,
      },
      'GET /api/v1/equipment': {
        items: [
          {
            equipment_id: 1,
            name: 'Krampon 42',
            stock_qty: 2,
            status: 'AKTIF',
            serial_no: null,
          },
        ],
        total: 1,
        page: 1,
        page_size: 100,
      },
      'POST /api/v1/assignments': apiError(
        409,
        'BUSINESS_RULE',
        'Bu kişinin gecikmiş zimmeti var. Yeni zimmet için Yönetici onayı gerekir.',
        { rule: 'BR-09' },
      ),
    })
    window.localStorage.setItem('stets.v1.hadSession', '1')
    window.history.replaceState(null, '', '/zimmet')
    render(<App />)

    await screen.findByRole('table', { name: 'Kişi listesi' })
    await userEvent.click(screen.getByRole('tab', { name: 'Aktif Zimmetler' }))
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Kişi seçin' }), '1')
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Ekipman seçin' }), '1')
    await userEvent.click(screen.getByRole('button', { name: 'Zimmet Ver' }))

    await waitFor(() =>
      expect(api.calls.some((call) => call.path === '/api/v1/assignments')).toBe(true),
    )
    expect(screen.getByText(/Bu kişinin gecikmiş zimmeti var/)).toBeInTheDocument()
    expect(await screen.findByRole('textbox', { name: 'Gerekçe' })).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Yönetici istisnası ile zimmetle' }),
    ).toBeInTheDocument()
    expect(api.calls.filter((call) => call.method === 'POST')).toHaveLength(1)
  })
})
