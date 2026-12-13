import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { mockApi } from '../../test/api-mock'

const baseRoutes = {
  'GET /api/v1/auth/me': {
    user_id: 1,
    full_name: 'Depo',
    email: 'depo@stets.local',
    role: { role_id: 2, role_name: 'DEPO_SORUMLUSU' },
  },
  'GET /api/v1/roles': [],
}

describe('PersonDetailPage (#27)', () => {
  it('renders person history rows and attached returns', async () => {
    mockApi({
      ...baseRoutes,
      'GET /api/v1/persons/1/assignments': {
        person: {
          person_id: 1,
          full_name: 'Can Kaya',
          person_type: 'PERSONEL',
          team_unit: 'Depo',
          phone: '555',
          is_active: true,
        },
        assignments: [
          {
            assignment_id: 2,
            person: { person_id: 1, full_name: 'Can Kaya' },
            equipment: { equipment_id: 1, name: 'Top', serial_no: null },
            issued_by: { user_id: 1, full_name: 'Depo' },
            quantity: 2,
            returned_qty: 1,
            open_qty: 1,
            issue_date: '2026-12-10',
            due_date: '2026-12-20',
            return_date: null,
            return_condition: null,
            status: 'ACIK',
            is_overdue: false,
            returns: [
              {
                return_id: 1,
                assignment_id: 2,
                quantity: 1,
                return_condition: 'SAGLAM',
                return_date: '2026-12-11',
                received_by: 1,
                fault_id: null,
                note: null,
              },
            ],
          },
        ],
      },
    })
    window.localStorage.setItem('stets.v1.hadSession', '1')
    window.history.replaceState(null, '', '/zimmet/kisiler/1')
    render(<App />)
    expect((await screen.findAllByText('Can Kaya')).length).toBeGreaterThan(0)
    expect(await screen.findByText('Top')).toBeInTheDocument()
    expect(screen.getByText('1 kayıt')).toBeInTheDocument()
  })

  it('renders the empty history state', async () => {
    mockApi({
      ...baseRoutes,
      'GET /api/v1/persons/1/assignments': {
        person: {
          person_id: 1,
          full_name: 'Boş Kişi',
          person_type: 'SPORCU',
          team_unit: null,
          phone: null,
          is_active: false,
        },
        assignments: [],
      },
    })
    window.localStorage.setItem('stets.v1.hadSession', '1')
    window.history.replaceState(null, '', '/zimmet/kisiler/1')
    render(<App />)
    expect(await screen.findByText('Bu kişiye ait zimmet kaydı yok.')).toBeInTheDocument()
  })
})
