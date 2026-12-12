import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { mockApi } from '../../test/api-mock'

const CAN = {
  person_id: 1,
  full_name: 'Can Kaya',
  person_type: 'PERSONEL' as const,
  team_unit: null,
  phone: null,
  is_active: true,
}
const SPORCU = {
  ...CAN,
  person_id: 2,
  full_name: 'Sporcu 22',
}

function openAssignments() {
  const api = mockApi({
    'GET /api/v1/auth/me': {
      user_id: 1,
      full_name: 'Depo',
      email: 'depo@stets.local',
      role: { role_id: 2, role_name: 'DEPO_SORUMLUSU' },
    },
    'GET /api/v1/roles': [],
    'GET /api/v1/persons': ({ query }) => ({
      items: query.get('q') === 'Sporcu 22' ? [SPORCU] : [CAN, SPORCU],
      total: query.get('q') === 'Sporcu 22' ? 1 : 2,
      page: 1,
      page_size: 20,
    }),
    'GET /api/v1/assignments': { items: [], total: 0, page: 1, page_size: 20 },
    'GET /api/v1/equipment': { items: [], total: 0, page: 1, page_size: 100 },
  })
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', '/zimmet')
  render(<App />)
  return api
}

describe('Assignments person search (#46)', () => {
  it('keeps the selected assignment person when searching the table', async () => {
    openAssignments()
    await screen.findByRole('table', { name: 'Kişi listesi' })

    const assignmentPerson = screen.getByRole('combobox', { name: 'Kişi seçin' })
    await waitFor(() => expect(within(assignmentPerson).getByText('Can Kaya')).toBeInTheDocument())
    await userEvent.selectOptions(assignmentPerson, '1')
    await userEvent.type(screen.getByRole('textbox', { name: 'Kişi ara' }), 'Sporcu 22')
    await userEvent.keyboard('{Enter}')

    await waitFor(() => expect(within(assignmentPerson).getByText('Can Kaya')).toBeInTheDocument())
  })
})
