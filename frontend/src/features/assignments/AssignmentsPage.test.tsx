import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { mockApi } from '../../test/api-mock'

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
