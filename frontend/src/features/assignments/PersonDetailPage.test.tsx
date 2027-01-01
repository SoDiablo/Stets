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

/** UI-6 / F5: the page follows the Card/Table/Badge style of the other screens. */
describe('UI-6 F5 Kisi Detayi', () => {
  it('shows the header card, the three stat boxes and the assignment table', async () => {
    mockApi({
      ...baseRoutes,
      'GET /api/v1/persons/1/assignments': {
        person: {
          person_id: 1,
          full_name: 'Elif Sahin',
          person_type: 'SPORCU',
          team_unit: 'Kadin A Takimi',
          phone: '0532 000 00 02',
          is_active: true,
        },
        assignments: [
          {
            assignment_id: 2,
            person: { person_id: 1, full_name: 'Elif Sahin' },
            equipment: { equipment_id: 1, name: 'Kaleci Eldiveni', serial_no: 'STETS-KAL-001' },
            issued_by: { user_id: 1, full_name: 'Ahmet Demir', phone: '0533 444 55 66' },
            quantity: 2,
            returned_qty: 0,
            open_qty: 2,
            issue_date: '2026-11-05',
            due_date: '2026-12-05',
            return_date: null,
            return_condition: null,
            status: 'GECIKMIS',
            is_overdue: true,
            returns: [],
          },
          {
            assignment_id: 3,
            person: { person_id: 1, full_name: 'Elif Sahin' },
            equipment: { equipment_id: 2, name: 'Futbol Topu', serial_no: null },
            issued_by: { user_id: 1, full_name: 'Depo' },
            quantity: 1,
            returned_qty: 1,
            open_qty: 0,
            issue_date: '2026-11-10',
            due_date: '2026-12-10',
            return_date: '2026-11-20',
            return_condition: 'SAGLAM',
            status: 'KAPANDI',
            is_overdue: false,
            returns: [
              {
                return_id: 1,
                assignment_id: 3,
                quantity: 1,
                return_condition: 'HASARLI',
                return_date: '2026-11-20',
                received_by: 1,
                fault_id: 7,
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

    // Header card: name, type badge, team, phone and status badge.
    expect((await screen.findAllByText('Elif Sahin')).length).toBeGreaterThan(0)
    expect(screen.getByText('Sporcu')).toBeInTheDocument()
    expect(screen.getByText('Kadin A Takimi')).toBeInTheDocument()
    expect(screen.getByText('0532 000 00 02')).toBeInTheDocument()
    expect(screen.getByText('Aktif')).toBeInTheDocument()
    // The avatar shows the initials and the details carry their labels.
    expect(screen.getByText('ES')).toBeInTheDocument()
    expect(screen.getByText('Takım / Birim')).toBeInTheDocument()
    expect(screen.getByText('Telefon')).toBeInTheDocument()

    // The three stat boxes.
    expect(screen.getByText('Açık')).toBeInTheDocument()
    expect(screen.getAllByText('Gecikmiş').length).toBeGreaterThan(0)
    expect(screen.getByText('Toplam')).toBeInTheDocument()
    expect(screen.getByText('zimmet kaydı')).toBeInTheDocument()

    // The assignments as a table.
    const table = await screen.findByRole('table', { name: 'Kişinin zimmet geçmişi' })
    expect(table).toBeInTheDocument()
    expect(screen.getByText('Kaleci Eldiveni')).toBeInTheDocument()
    expect(screen.getByText('STETS-KAL-001')).toBeInTheDocument()
    expect(screen.getByText('Ahmet Demir')).toBeInTheDocument()
    expect(screen.getByText('0533 444 55 66')).toBeInTheDocument()
    expect(screen.getByText('Telefon kayıtlı değil')).toBeInTheDocument()

    // The returns as an expandable row with the condition badge and the fault link.
    expect(screen.getByText('1 kayıt')).toBeInTheDocument()
    expect(screen.getByText('Hasarlı')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Arıza #7' })).toBeInTheDocument()
  })
})
