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

const MANAGER = {
  user_id: 2,
  full_name: 'Yonetici',
  email: 'yonetici@stets.local',
  role: { role_id: 1, role_name: 'YONETICI' },
}

function openAssignments() {
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', '/zimmet')
  render(<App />)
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
    openAssignments()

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
    openAssignments()
    await screen.findByRole('table', { name: 'Kişi listesi' })

    // The assignment form is on its own tab (UI-1), so switch to it first.
    await userEvent.click(screen.getByRole('tab', { name: 'Aktif Zimmetler' }))
    const assignmentPerson = screen.getByRole('combobox', { name: 'Kişi seçin' })
    await waitFor(() => expect(within(assignmentPerson).getByText('Can Kaya')).toBeInTheDocument())
    await userEvent.selectOptions(assignmentPerson, '1')

    // Searching the table on the persons tab must not empty the selection.
    await userEvent.click(screen.getByRole('tab', { name: 'Kişiler' }))
    await userEvent.type(screen.getByRole('searchbox', { name: 'Kişi ara' }), 'Sporcu 22')
    await waitFor(() =>
      expect(screen.getByRole('table', { name: 'Kişi listesi' })).toHaveTextContent('Sporcu 22'),
    )
    await userEvent.click(screen.getByRole('tab', { name: 'Aktif Zimmetler' }))
    await waitFor(() =>
      expect(
        within(screen.getByRole('combobox', { name: 'Kişi seçin' })).getByText('Can Kaya'),
      ).toBeInTheDocument(),
    )
  })
})

describe('Person form validation (#67)', () => {
  it('shows a Turkish required error and does not call the API for an empty name', async () => {
    const api = mockApi({
      ...baseRoutes(),
      'GET /api/v1/persons': { items: [], total: 0, page: 1, page_size: 20 },
    })
    openAssignments()

    await screen.findByRole('heading', { name: 'Kişiler' })
    // The card header button opens the modal (the empty state has a second one).
    await userEvent.click(screen.getAllByRole('button', { name: 'Kişi Ekle' })[0])
    const dialog = await screen.findByRole('dialog', { name: 'Kişi Ekle' })
    await userEvent.click(within(dialog).getByRole('button', { name: 'Kişi Ekle' }))

    expect(within(dialog).getByText('Ad Soyad zorunludur.')).toBeInTheDocument()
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
    openAssignments()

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
    openAssignments()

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
    openAssignments()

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
      'GET /api/v1/auth/me': MANAGER,
      'GET /api/v1/persons': { items: [PEOPLE[0]], total: 1, page: 1, page_size: 20 },
    })
    openAssignments()

    await screen.findByRole('table', { name: 'Kişi listesi' })
    expect(screen.queryByRole('button', { name: 'Düzenle' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Kişi Ekle' })).not.toBeInTheDocument()
  })
})

describe('Manager overdue exception (#84)', () => {
  it('shows BR-09 and the manager reason form after an overdue refusal', async () => {
    const api = mockApi({
      ...baseRoutes(),
      'GET /api/v1/auth/me': MANAGER,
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
    openAssignments()

    await screen.findByRole('table', { name: 'Kişi listesi' })
    await userEvent.click(screen.getByRole('tab', { name: 'Aktif Zimmetler' }))
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Kişi seçin' }), '1')
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Ekipman seçin' }), '1')
    await userEvent.click(screen.getByRole('button', { name: 'Zimmet Ver' }))

    await waitFor(() =>
      expect(api.calls.some((call) => call.path === '/api/v1/assignments')).toBe(true),
    )
    expect(screen.getAllByText(/Bu kişinin gecikmiş zimmeti var/).length).toBeGreaterThan(0)
    expect(await screen.findByRole('textbox', { name: 'Gerekçe' })).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: 'Yönetici istisnası ile zimmetle' }),
    ).toBeInTheDocument()
    expect(api.calls.filter((call) => call.method === 'POST')).toHaveLength(1)
  })
})

describe('UI-1 Zimmet / Iade layout', () => {
  it('shows only the persons panel on the Kişiler tab', async () => {
    mockApi({
      ...baseRoutes(),
      'GET /api/v1/persons': { items: [PEOPLE[0]], total: 1, page: 1, page_size: 20 },
    })
    openAssignments()

    await screen.findByRole('table', { name: 'Kişi listesi' })
    // The "Zimmet Ver" form belongs to the other tab only.
    expect(screen.queryByRole('button', { name: 'Zimmet Ver' })).not.toBeInTheDocument()
    expect(screen.queryByRole('combobox', { name: 'Kişi seçin' })).not.toBeInTheDocument()
  })

  it('shows only the assignment panel on the Aktif Zimmetler tab', async () => {
    mockApi({
      ...baseRoutes(),
      'GET /api/v1/persons': { items: [PEOPLE[0]], total: 1, page: 1, page_size: 20 },
    })
    openAssignments()

    await screen.findByRole('table', { name: 'Kişi listesi' })
    await userEvent.click(screen.getByRole('tab', { name: 'Aktif Zimmetler' }))

    expect(screen.getByRole('button', { name: 'Zimmet Ver' })).toBeInTheDocument()
    expect(screen.queryByRole('table', { name: 'Kişi listesi' })).not.toBeInTheDocument()
  })

  it('keeps the add-person fields out of the page until the modal is opened', async () => {
    mockApi({
      ...baseRoutes(),
      'GET /api/v1/persons': { items: [PEOPLE[0]], total: 1, page: 1, page_size: 20 },
    })
    openAssignments()

    await screen.findByRole('table', { name: 'Kişi listesi' })
    expect(screen.queryByRole('textbox', { name: 'Ad soyad' })).not.toBeInTheDocument()

    await userEvent.click(screen.getAllByRole('button', { name: 'Kişi Ekle' })[0])
    const dialog = await screen.findByRole('dialog', { name: 'Kişi Ekle' })
    expect(within(dialog).getByRole('textbox', { name: 'Ad soyad' })).toBeInTheDocument()
    expect(within(dialog).getByRole('combobox', { name: 'Kişi türü' })).toBeInTheDocument()
    expect(within(dialog).getByRole('textbox', { name: 'Birim veya takım' })).toBeInTheDocument()
    expect(within(dialog).getByRole('textbox', { name: 'Telefon' })).toBeInTheDocument()
  })

  it('shows the person type and the status as badges and the name as the only link', async () => {
    mockApi({
      ...baseRoutes(),
      'GET /api/v1/persons': {
        items: [{ ...PEOPLE[0], full_name: 'Can Kaya', person_type: 'SPORCU' }],
        total: 1,
        page: 1,
        page_size: 20,
      },
    })
    openAssignments()

    await screen.findByRole('table', { name: 'Kişi listesi' })
    const row = screen.getByRole('table', { name: 'Kişi listesi' }).querySelector('tbody tr')
    expect(row).not.toBeNull()
    const cell = row as HTMLElement
    // The type and the status are badges, not links.
    expect(within(cell).getByText('Sporcu')).toBeInTheDocument()
    expect(within(cell).getByText('Aktif')).toBeInTheDocument()
    const links = cell.querySelectorAll('a')
    expect(links).toHaveLength(1)
    expect(links[0]).toHaveTextContent('Can Kaya')
  })

  it('leaves the Istisna column empty when there is no open exception', async () => {
    mockApi({
      ...baseRoutes(),
      'GET /api/v1/persons': {
        items: [{ ...PEOPLE[0], has_open_assignment_exception: false }],
        total: 1,
        page: 1,
        page_size: 20,
      },
    })
    openAssignments()

    await screen.findByRole('table', { name: 'Kişi listesi' })
    const row = screen.getByRole('table', { name: 'Kişi listesi' }).querySelector('tbody tr')
    const cells = row?.querySelectorAll('td')
    expect(cells?.[4]?.textContent?.trim()).toBe('')
  })

  it('shows an Istisna badge when an open exception exists', async () => {
    mockApi({
      ...baseRoutes(),
      'GET /api/v1/persons': {
        items: [{ ...PEOPLE[0], has_open_assignment_exception: true }],
        total: 1,
        page: 1,
        page_size: 20,
      },
    })
    openAssignments()

    await screen.findByRole('table', { name: 'Kişi listesi' })
    expect(screen.getByText('Açık')).toBeInTheDocument()
  })

  it('labels the four assignment fields and shows the available quantity', async () => {
    mockApi({
      ...baseRoutes(),
      'GET /api/v1/persons': { items: [PEOPLE[0]], total: 1, page: 1, page_size: 20 },
      'GET /api/v1/equipment': {
        items: [
          {
            equipment_id: 1,
            name: 'Futbol Topu',
            stock_qty: 24,
            status: 'AKTIF',
            serial_no: null,
          },
        ],
        total: 1,
        page: 1,
        page_size: 100,
      },
    })
    openAssignments()

    await screen.findByRole('table', { name: 'Kişi listesi' })
    await userEvent.click(screen.getByRole('tab', { name: 'Aktif Zimmetler' }))

    expect(screen.getByText('Kişi', { selector: 'label' })).toBeInTheDocument()
    expect(screen.getByText('Ekipman', { selector: 'label' })).toBeInTheDocument()
    expect(screen.getByText('Miktar', { selector: 'label' })).toBeInTheDocument()
    expect(screen.getByText('Teslim tarihi', { selector: 'label' })).toBeInTheDocument()

    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Ekipman seçin' }), '1')
    expect(screen.getByText('Kullanılabilir: 24')).toBeInTheDocument()
  })

  it('puts the overdue toggle in the card header of the assignments card', async () => {
    mockApi({
      ...baseRoutes(),
      'GET /api/v1/persons': { items: [PEOPLE[0]], total: 1, page: 1, page_size: 20 },
    })
    openAssignments()

    await screen.findByRole('table', { name: 'Kişi listesi' })
    await userEvent.click(screen.getByRole('tab', { name: 'Aktif Zimmetler' }))

    expect(screen.getByRole('checkbox', { name: 'Yalnız gecikmiş zimmetler' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Aktif Zimmetler' })).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Zimmet Ver' })).toBeInTheDocument()
  })
})
