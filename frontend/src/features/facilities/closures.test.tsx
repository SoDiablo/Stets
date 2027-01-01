import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { apiError, mockApi, type ApiCall, type RouteHandler } from '../../test/api-mock'
import { istanbulLocalToIso } from './closures'

type Role = 'YONETICI' | 'DEPO_SORUMLUSU' | 'TEKNIK_PERSONEL'
const ROLE_IDS: Record<Role, number> = { YONETICI: 1, DEPO_SORUMLUSU: 2, TEKNIK_PERSONEL: 3 }
const PAGE_LOAD = { timeout: 5000 }

const DETAIL = {
  facility_id: 7,
  name: 'Kort 1',
  facility_type: 'Tenis Kortu',
  surface_type: null,
  location: null,
  capacity: 4,
  status: 'ACIK',
  last_maintenance_date: null,
  next_maintenance_date: null,
  open_fault_count: 0,
  area_type: 'TENIS',
  parent_facility_id: null,
  qr_enabled: false,
  parent_facility_name: null,
  support_areas: [],
  opens_at: '08:00:00',
  closes_at: '23:00:00',
}

const CLOSURE = {
  closure_id: 3,
  starts_at: '2027-01-12T09:00:00Z',
  ends_at: '2027-01-12T12:00:00Z',
  reason: 'Zemin onarımı',
  created_by_name: 'Zeynep Arslan',
}
const page = (items: unknown[]) => ({ items, total: items.length, page: 1, page_size: 20 })

function openDetail(role: Role, routes: Record<string, unknown> = {}) {
  const api = mockApi({
    'GET /api/v1/auth/me': {
      user_id: 1,
      full_name: 'Ayşe Yılmaz',
      email: 'kullanici@stets.local',
      role: { role_id: ROLE_IDS[role], role_name: role },
    },
    'GET /api/v1/facilities/:id': DETAIL,
    'GET /api/v1/notifications': { items: [], unread_count: 0 },
    'GET /api/v1/reservations/closures': page([CLOSURE]),
    ...(routes as Record<string, RouteHandler>),
  })
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', '/sahalar/7')
  render(<App />)
  return api
}

async function openTab() {
  await screen.findByRole('heading', { level: 1, name: 'Kort 1' }, PAGE_LOAD)
  await userEvent.click(screen.getByRole('tab', { name: 'Kapanışlar' }))
}

const closureCalls = (calls: ApiCall[], method: string) =>
  calls.filter((call) => call.method === method && call.path === '/api/v1/reservations/closures')

describe('istanbulLocalToIso', () => {
  it('reads the value as Istanbul time (UTC+3) and sends UTC', () => {
    expect(istanbulLocalToIso('2027-01-12T12:00')).toBe('2027-01-12T09:00:00.000Z')
    expect(istanbulLocalToIso('2027-01-13T01:30')).toBe('2027-01-12T22:30:00.000Z')
  })
})

describe('Kapanışlar (P3-Hi3, #132)', () => {
  it.each(['YONETICI', 'TEKNIK_PERSONEL'] as const)(
    '%s sees the tab, the button and the list with the creator',
    async (role) => {
      const api = openDetail(role)
      await openTab()

      expect(screen.getByRole('button', { name: 'Kapanış ekle' })).toBeInTheDocument()
      const table = await screen.findByRole('table', { name: 'Kapanışlar' })
      expect(
        within(table)
          .getAllByRole('columnheader')
          .map((th) => th.textContent),
      ).toEqual(['Başlangıç', 'Bitiş', 'Gerekçe', 'Oluşturan'])
      const [row] = within(table).getAllByRole('row').slice(1)
      expect(within(row).getByText('12.01.2027 12:00')).toBeInTheDocument()
      expect(within(row).getByText('12.01.2027 15:00')).toBeInTheDocument()
      expect(within(row).getByText('Zemin onarımı')).toBeInTheDocument()
      expect(within(row).getByText('Zeynep Arslan')).toBeInTheDocument()
      expect(closureCalls(api.calls, 'GET')[0].query.get('facility_id')).toBe('7')
    },
  )

  it('Depo Sorumlusu sees neither the tab nor the button and asks for nothing', async () => {
    const api = openDetail('DEPO_SORUMLUSU')
    await screen.findByRole('heading', { level: 1, name: 'Kort 1' }, PAGE_LOAD)

    expect(screen.queryByRole('tab', { name: 'Kapanışlar' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Kapanış ekle' })).not.toBeInTheDocument()
    expect(closureCalls(api.calls, 'GET')).toEqual([])
  })

  it('an empty list says so', async () => {
    openDetail('YONETICI', { 'GET /api/v1/reservations/closures': page([]) })
    await openTab()

    expect(await screen.findByText('Kapanış yok')).toBeInTheDocument()
  })

  it('a failed list shows the error state', async () => {
    openDetail('YONETICI', {
      'GET /api/v1/reservations/closures': apiError(500, 'INTERNAL_ERROR', 'Hata'),
    })
    await openTab()

    expect(await screen.findByText('Liste yüklenemedi')).toBeInTheDocument()
  })

  it('checks reason and time order before calling the server', async () => {
    const api = openDetail('TEKNIK_PERSONEL')
    await openTab()

    await userEvent.click(screen.getByRole('button', { name: 'Kapanış ekle' }))
    const dialog = await screen.findByRole('dialog', { name: 'Kapanış ekle' })
    await userEvent.type(
      within(dialog).getByLabelText('Başlangıç tarihi ve saati'),
      '2027-01-12T15:00',
    )
    await userEvent.type(within(dialog).getByLabelText('Bitiş tarihi ve saati'), '2027-01-12T12:00')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Kaydet' }))

    expect(await within(dialog).findByText('Kapanış için gerekçe yazın.')).toBeInTheDocument()
    expect(
      within(dialog).getByText('Kapanış bitişi başlangıcından sonra olmalıdır.'),
    ).toBeInTheDocument()
    expect(closureCalls(api.calls, 'POST')).toEqual([])
  })

  it('a reason longer than 500 characters is refused', async () => {
    const api = openDetail('YONETICI')
    await openTab()

    await userEvent.click(screen.getByRole('button', { name: 'Kapanış ekle' }))
    const dialog = await screen.findByRole('dialog', { name: 'Kapanış ekle' })
    await userEvent.type(
      within(dialog).getByLabelText('Başlangıç tarihi ve saati'),
      '2027-01-12T12:00',
    )
    await userEvent.type(within(dialog).getByLabelText('Bitiş tarihi ve saati'), '2027-01-12T15:00')
    await userEvent.click(within(dialog).getByLabelText('Kapanış gerekçesi'))
    await userEvent.paste('x'.repeat(501))
    await userEvent.click(within(dialog).getByRole('button', { name: 'Kaydet' }))

    expect(
      await within(dialog).findByText('Gerekçe en fazla 500 karakter olabilir.'),
    ).toBeInTheDocument()
    expect(closureCalls(api.calls, 'POST')).toEqual([])
  })

  it('sends UTC times, shows "X randevu ertelendi." and reloads the list', async () => {
    let created = false
    const api = openDetail('YONETICI', {
      'GET /api/v1/reservations/closures': () => page(created ? [CLOSURE] : []),
      'POST /api/v1/reservations/closures': () => {
        created = true
        return { closure_id: 3, postponed_count: 4 }
      },
    })
    await openTab()
    expect(await screen.findByText('Kapanış yok')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Kapanış ekle' }))
    const dialog = await screen.findByRole('dialog', { name: 'Kapanış ekle' })
    await userEvent.type(
      within(dialog).getByLabelText('Başlangıç tarihi ve saati'),
      '2027-01-12T12:00',
    )
    await userEvent.type(within(dialog).getByLabelText('Bitiş tarihi ve saati'), '2027-01-12T15:00')
    await userEvent.type(within(dialog).getByLabelText('Kapanış gerekçesi'), '  Zemin onarımı ')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Kaydet' }))

    expect(await screen.findByText('4 randevu ertelendi.')).toBeInTheDocument()
    expect(closureCalls(api.calls, 'POST')[0].body).toEqual({
      facility_id: 7,
      starts_at: '2027-01-12T09:00:00.000Z',
      ends_at: '2027-01-12T12:00:00.000Z',
      reason: 'Zemin onarımı',
    })
    await waitFor(() =>
      expect(screen.queryByRole('dialog', { name: 'Kapanış ekle' })).not.toBeInTheDocument(),
    )
    expect(await screen.findByRole('table', { name: 'Kapanışlar' })).toBeInTheDocument()
  })

  it('cannot be sent twice while saving', async () => {
    let release: (value: unknown) => void = () => undefined
    const api = openDetail('YONETICI', {
      'POST /api/v1/reservations/closures': () =>
        new Promise((resolve) => {
          release = () => resolve({ closure_id: 3, postponed_count: 0 })
        }),
    })
    await openTab()

    await userEvent.click(screen.getByRole('button', { name: 'Kapanış ekle' }))
    const dialog = await screen.findByRole('dialog', { name: 'Kapanış ekle' })
    await userEvent.type(
      within(dialog).getByLabelText('Başlangıç tarihi ve saati'),
      '2027-01-12T12:00',
    )
    await userEvent.type(within(dialog).getByLabelText('Bitiş tarihi ve saati'), '2027-01-12T15:00')
    await userEvent.type(within(dialog).getByLabelText('Kapanış gerekçesi'), 'Bakım')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Kaydet' }))

    const busy = await within(dialog).findByRole('button', { name: /Kaydediliyor/ })
    expect(busy).toBeDisabled()
    await userEvent.click(busy)
    expect(closureCalls(api.calls, 'POST')).toHaveLength(1)
    release(null)
    expect(await screen.findByText('0 randevu ertelendi.')).toBeInTheDocument()
  })

  it('a server field error is shown at its field', async () => {
    const message = 'Kapanış bitişi başlangıcından sonra olmalıdır.'
    openDetail('YONETICI', {
      'POST /api/v1/reservations/closures': apiError(
        400,
        'VALIDATION_ERROR',
        'Girilen bilgiler geçersiz.',
        {
          details: { fields: { ends_at: message } },
        },
      ),
    })
    await openTab()

    await userEvent.click(screen.getByRole('button', { name: 'Kapanış ekle' }))
    const dialog = await screen.findByRole('dialog', { name: 'Kapanış ekle' })
    await userEvent.type(
      within(dialog).getByLabelText('Başlangıç tarihi ve saati'),
      '2027-01-12T12:00',
    )
    await userEvent.type(within(dialog).getByLabelText('Bitiş tarihi ve saati'), '2027-01-12T15:00')
    await userEvent.type(within(dialog).getByLabelText('Kapanış gerekçesi'), 'Bakım')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Kaydet' }))

    expect(await within(dialog).findByText(message)).toBeInTheDocument()
    expect(within(dialog).getByLabelText('Bitiş tarihi ve saati')).toHaveAttribute(
      'aria-invalid',
      'true',
    )
  })
})
