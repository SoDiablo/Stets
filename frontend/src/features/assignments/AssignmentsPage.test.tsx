import { render, screen, waitFor } from '@testing-library/react'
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

describe('Assignments pagination (#45)', () => {
  it('requests page two and keeps all people available for assignment selection', async () => {
    const api = mockApi({
      'GET /api/v1/auth/me': {
        user_id: 1,
        full_name: 'Depo',
        email: 'depo@stets.local',
        role: { role_id: 2, role_name: 'DEPO_SORUMLUSU' },
      },
      'GET /api/v1/roles': [],
      'GET /api/v1/persons': ({ query }) => ({
        items: query.get('page') === '2' ? PEOPLE.slice(20) : PEOPLE.slice(0, 20),
        total: 24,
        page: Number(query.get('page') ?? 1),
        page_size: Number(query.get('page_size') ?? 20),
      }),
      'GET /api/v1/assignments': { items: [], total: 0, page: 1, page_size: 20 },
      'GET /api/v1/equipment': { items: [], total: 0, page: 1, page_size: 100 },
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
