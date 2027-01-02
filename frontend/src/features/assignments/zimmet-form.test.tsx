/** Faster Zimmet Ver and İade Al (#116): search, person card, pen, defaults. */
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { formatDate } from '../../shared/format'
import { mockApi, type RouteHandler } from '../../test/api-mock'
import { addDays } from '../maintenance/plan-schema'
import { todayIso } from '../maintenance/record-schema'
import type { Person } from './api'

const AYSE: Person = {
  person_id: 1,
  full_name: 'Ayşe Yılmaz',
  person_type: 'SPORCU',
  team_unit: 'U19',
  phone: '0532 111 22 33',
  is_active: true,
}
const ALI: Person = { ...AYSE, person_id: 2, full_name: 'Ali Yıldız', phone: '0533 444 55 66' }
const BALL = {
  equipment_id: 1,
  name: 'Futbol Topu',
  stock_qty: 30,
  status: 'AKTIF',
  serial_no: null,
  track_type: 'SAYIMLI',
}
const CAMERA = {
  ...BALL,
  equipment_id: 2,
  name: 'Kamera',
  stock_qty: 1,
  serial_no: 'K-1',
  track_type: 'SERINO',
}
const OPEN = {
  assignment_id: 9,
  person: AYSE,
  equipment: { equipment_id: 1, name: 'Futbol Topu', serial_no: null },
  issued_by: { user_id: 1, full_name: 'Depo', phone: null },
  quantity: 3,
  returned_qty: 0,
  open_qty: 3,
  issue_date: '2026-12-01',
  due_date: '2030-01-01',
  return_date: null,
  return_condition: null,
  status: 'ACIK',
  is_overdue: false,
}
const page = (items: unknown[]) => ({ items, total: items.length, page: 1, page_size: 20 })

async function open(
  { person = AYSE, held = [] as object[], role = 'DEPO_SORUMLUSU' } = {},
  routes: Record<string, unknown> = {},
) {
  const api = mockApi({
    'GET /api/v1/auth/me': {
      user_id: 1,
      full_name: 'Test',
      email: 'test@test.local',
      role: { role_id: 1, role_name: role },
    },
    'GET /api/v1/persons': page([person, ALI]),
    'GET /api/v1/persons/:id/assignments': { person, assignments: held },
    'GET /api/v1/assignments': page([OPEN, { ...OPEN, assignment_id: 10, open_qty: 1 }]),
    'GET /api/v1/equipment': page([BALL, CAMERA]),
    'POST /api/v1/assignments': OPEN,
    ...routes,
  } as unknown as Record<string, RouteHandler>)
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', '/zimmet')
  render(<App />)
  await userEvent.click(await screen.findByRole('tab', { name: 'Aktif Zimmetler' }))
  return api
}

const searchBox = () => screen.getByRole('combobox', { name: 'Kişi' })
async function pick() {
  await userEvent.type(searchBox(), 'yıl')
  await userEvent.click(await screen.findByRole('option', { name: /Ayşe/ }))
  return screen.findByRole('region', { name: 'Seçilen kişi' })
}
const product = (id: string) =>
  userEvent.selectOptions(screen.getByRole('combobox', { name: 'Ekipman seçin' }), id)

describe('person search', () => {
  it('asks once after typing stops and picks with the keyboard', async () => {
    const api = await open()
    await userEvent.type(searchBox(), '0533')
    await screen.findByRole('option', { name: /Ali Yıldız/ })
    const searches = api.calls.filter((call) => call.query.get('q'))
    expect(searches.map((call) => call.query.get('q'))).toEqual(['0533'])

    await userEvent.keyboard('{ArrowDown}')
    const list = screen.getByRole('listbox', { name: 'Kişi sonuçları' })
    expect(within(list).getByRole('option', { selected: true })).toHaveTextContent('Ali Yıldız')
    await userEvent.keyboard('{ArrowDown}{ArrowUp}{Enter}')

    await screen.findByRole('region', { name: 'Seçilen kişi' })
    expect(api.calls.some((call) => call.path === '/api/v1/persons/2/assignments')).toBe(true)
  })

  it('drops the chosen person when a new search starts', async () => {
    await open()
    await pick()
    await userEvent.type(searchBox(), 'a')
    expect(screen.queryByRole('region', { name: 'Seçilen kişi' })).not.toBeInTheDocument()
    await userEvent.keyboard('{Escape}')
    expect(searchBox()).toHaveValue('')
  })

  it('says so when nobody matches', async () => {
    await open({}, { 'GET /api/v1/persons': page([]) })
    await userEvent.type(searchBox(), 'xyz')
    expect(await screen.findByText('Bu aramaya uyan kayıt yok.')).toBeInTheDocument()
  })
})

describe('person card', () => {
  it('shows who it is and the open zimmets, without a warning', async () => {
    await open({ held: [OPEN, { ...OPEN, assignment_id: 8, status: 'KAPANDI' }] })
    const card = await pick()

    expect(card).toHaveTextContent('Sporcu')
    expect(card).toHaveTextContent('0532 111 22 33')
    expect(card).toHaveTextContent('U19')
    await waitFor(() => expect(card).toHaveTextContent('Açık zimmet1'))
    expect(within(card).queryByRole('alert')).not.toBeInTheDocument()
  })

  it('warns Depo about an overdue zimmet before submitting', async () => {
    await open({ held: [{ ...OPEN, status: 'GECIKMIS', is_overdue: true }] })
    const card = await pick()

    expect(await within(card).findByRole('alert')).toHaveTextContent(
      'Bu kişinin gecikmiş zimmeti var. Yeni zimmet için Yönetici istisnası gerekir.',
    )
    expect(screen.queryByLabelText('Yönetici istisnası formu')).not.toBeInTheDocument()
  })

  it('lets the Yönetici give the exception at once, then says it is open', async () => {
    const person = { ...AYSE, has_open_assignment_exception: false }
    await open(
      { person, role: 'YONETICI', held: [{ ...OPEN, status: 'GECIKMIS', is_overdue: true }] },
      {
        'POST /api/v1/persons/1/assignment-exceptions': () => {
          person.has_open_assignment_exception = true
          return person
        },
      },
    )
    const card = await pick()
    await userEvent.type(await screen.findByRole('textbox', { name: 'Gerekçe' }), 'Turnuva için')
    await userEvent.click(screen.getByRole('button', { name: 'Yönetici istisnası ile zimmetle' }))

    expect(await within(card).findByText(/istisna tanındı/)).toBeInTheDocument()
    expect(screen.queryByLabelText('Yönetici istisnası formu')).not.toBeInTheDocument()
    expect(
      within(card).getByRole('button', { name: 'Kişi bilgilerini düzenle' }),
    ).toBeInTheDocument()
  })

  it('warns about a passive person and a missing phone', async () => {
    await open({ person: { ...AYSE, is_active: false, phone: null } })
    const card = await pick()

    expect(within(card).getByText('Pasif kişiye zimmet verilemez.')).toBeInTheDocument()
    expect(within(card).getByText(/Telefon numarası kayıtlı değil/)).toBeInTheDocument()
  })

  it('edits the person on top of the form and keeps the other choices', async () => {
    const person = { ...AYSE, phone: null as string | null }
    const api = await open(
      { person },
      {
        'PATCH /api/v1/persons/1': () => {
          person.phone = '0532 999 88 77'
          return person
        },
      },
    )
    const card = await pick()
    await product('1')
    await userEvent.clear(screen.getByLabelText('Miktar'))
    await userEvent.type(screen.getByLabelText('Miktar'), '4')
    await userEvent.click(within(card).getByRole('button', { name: 'Kişi bilgilerini düzenle' }))

    const dialog = screen.getByRole('dialog', { name: 'Kişiyi Düzenle' })
    await userEvent.type(within(dialog).getByLabelText('Telefon'), '05329998877')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Değişiklikleri Kaydet' }))

    await waitFor(() => expect(card).toHaveTextContent('0532 999 88 77'))
    expect(within(card).queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.getByRole('combobox', { name: 'Ekipman seçin' })).toHaveValue('1')
    expect(screen.getByLabelText('Miktar')).toHaveValue('4')
    expect(api.calls.some((call) => call.method === 'POST')).toBe(false)
  })
})

describe('defaults', () => {
  it('suggests one piece for 7 days and keeps only the person and date after a zimmet', async () => {
    const api = await open()
    const due = addDays(todayIso(), 7)
    expect(screen.getByLabelText('Teslim tarihi')).toHaveValue(formatDate(due))
    expect(screen.getByLabelText('Miktar')).toHaveValue('1')
    await pick()
    await product('1')
    await userEvent.clear(screen.getByLabelText('Miktar'))
    await userEvent.type(screen.getByLabelText('Miktar'), '3')
    await userEvent.click(screen.getByRole('button', { name: 'Zimmet Ver' }))

    expect(await screen.findByText('Zimmet verildi.')).toBeInTheDocument()
    expect(api.calls.find((call) => call.method === 'POST')?.body).toEqual({
      person_id: 1,
      equipment_id: 1,
      quantity: 3,
      due_date: due,
    })
    expect(screen.getByRole('region', { name: 'Seçilen kişi' })).toHaveTextContent('Ayşe Yılmaz')
    expect(screen.getByRole('combobox', { name: 'Ekipman seçin' })).toHaveValue('')
    expect(screen.getByLabelText('Miktar')).toHaveValue('1')
  })

  it('fixes the quantity of a product with a serial number to 1', async () => {
    await open()
    await product('1')
    await userEvent.clear(screen.getByLabelText('Miktar'))
    await userEvent.type(screen.getByLabelText('Miktar'), '5')
    await product('2')
    expect(screen.getByLabelText('Miktar')).toHaveValue('1')
    expect(screen.getByLabelText('Miktar')).toBeDisabled()
  })

  it('says what is missing instead of doing nothing', async () => {
    const api = await open()
    await userEvent.click(screen.getByRole('button', { name: 'Zimmet Ver' }))
    expect(screen.getByRole('alert')).toHaveTextContent('Kişi seçin.')
    expect(api.calls.some((call) => call.method === 'POST')).toBe(false)
  })

  it('starts every return with the open quantity and Sağlam', async () => {
    await open()
    const [first, second] = await screen.findAllByRole('button', { name: 'İade Al' })
    await userEvent.click(first)
    expect(screen.getByLabelText('İade miktarı')).toHaveValue('3')
    expect(screen.queryByLabelText('Hasar açıklaması')).not.toBeInTheDocument()
    await userEvent.selectOptions(screen.getByLabelText('İade durumu'), 'HASARLI')
    expect(screen.getByLabelText('Hasar açıklaması')).toBeInTheDocument()

    await userEvent.click(second)
    expect(screen.getByLabelText('İade miktarı')).toHaveValue('1')
    expect(screen.getByLabelText('İade durumu')).toHaveValue('SAGLAM')
  })
})
