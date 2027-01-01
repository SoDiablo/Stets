import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { App } from '../../app/App'
import { apiError, jsonResponse, mockApi, type RouteHandler } from '../../test/api-mock'
import type { RoleName } from '../../shared/labels/tr'
import type { NotificationItem } from './api'

const ROLE_IDS: Record<RoleName, number> = {
  YONETICI: 1,
  DEPO_SORUMLUSU: 2,
  TEKNIK_PERSONEL: 3,
  UYE: 4,
}

function item(overrides: Partial<NotificationItem> = {}): NotificationItem {
  return {
    source: 'notification',
    id: 5,
    alert_type: null,
    title: 'Randevunuz ertelendi',
    message: 'Yeni saat 19.00.',
    entity_type: 'reservation',
    entity_id: 7,
    is_read: false,
    created_at: '2027-01-02T09:00:00Z',
    ...overrides,
  }
}
const ALERT = item({
  source: 'alert',
  id: 3,
  alert_type: 'IADE_GECIKTI',
  title: null,
  message: 'İade gecikti: 2 gün.',
  entity_type: 'assignment',
  entity_id: 8,
})

/** A server that remembers what was read. */
function open(items: NotificationItem[], role: RoleName = 'UYE', extra: object = {}) {
  let rows = items
  const read =
    (source: string) =>
    ({ params }: { params: Record<string, string> }) => {
      rows = rows.map((row) =>
        row.source === source && row.id === Number(params.id) ? { ...row, is_read: true } : row,
      )
      return jsonResponse(null, 204)
    }
  const mock = mockApi({
    'GET /api/v1/auth/me': {
      user_id: 9,
      full_name: 'Elif Şahin',
      email: 'elif@test.local',
      role: { role_id: ROLE_IDS[role], role_name: role },
    },
    'GET /api/v1/notifications': () => ({
      items: rows,
      unread_count: rows.filter((row) => !row.is_read).length,
    }),
    'PATCH /api/v1/notifications/:id/read': read('notification'),
    'PATCH /api/v1/alerts/:id/read': read('alert'),
    'PATCH /api/v1/notifications/read-all': () => {
      rows = rows.map((row) => ({ ...row, is_read: true }))
      return jsonResponse(null, 204)
    },
    ...extra,
  } as unknown as Record<string, RouteHandler>)
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', '/ayarlar')
  render(<App />)
  return mock
}

async function openBell(name: string | RegExp = /^Bildirimler/) {
  await userEvent.click(await screen.findByRole('button', { name }))
  return within(screen.getByRole('region', { name: 'Bildirim listesi' }))
}
const patches = (mock: ReturnType<typeof open>) =>
  mock.calls.filter((call) => call.method === 'PATCH').map((call) => call.path)

afterEach(() => vi.useRealTimers())

describe('NotificationBell (P3-K3)', () => {
  it('shows the unread number and the list', async () => {
    open([item(), item({ id: 6, title: 'Eski', is_read: true })])

    const panel = await openBell('Bildirimler (1 okunmamış)')

    expect(panel.getByText('Randevunuz ertelendi')).toBeInTheDocument()
    expect(panel.getAllByRole('listitem')).toHaveLength(2)
    expect(panel.getAllByRole('button', { name: /okundu yap$/ })).toHaveLength(2) // one + "Tümünü"
  })

  it('explains an empty list and has nothing to mark', async () => {
    open([])

    const panel = await openBell('Bildirimler')

    expect(panel.getByText('Bildirim yok')).toBeInTheDocument()
    expect(panel.getByRole('button', { name: 'Tümünü okundu yap' })).toBeDisabled()
  })

  it('marks one entry as read', async () => {
    const mock = open([item(), ALERT], 'YONETICI')
    const panel = await openBell('Bildirimler (2 okunmamış)')

    await userEvent.click(panel.getByRole('button', { name: 'İade Gecikti: okundu yap' }))

    expect(
      await screen.findByRole('button', { name: 'Bildirimler (1 okunmamış)' }),
    ).toBeInTheDocument()
    expect(patches(mock)).toEqual(['/api/v1/alerts/3/read'])
  })

  it('"Tümünü okundu yap" resets the counter', async () => {
    open([item(), ALERT], 'YONETICI')
    const panel = await openBell('Bildirimler (2 okunmamış)')

    await userEvent.click(panel.getByRole('button', { name: 'Tümünü okundu yap' }))

    expect(await screen.findByRole('button', { name: 'Bildirimler' })).toBeInTheDocument()
    expect(panel.getByRole('button', { name: 'Tümünü okundu yap' })).toBeDisabled()
  })

  it('a click opens the record, marks it as read and closes the list', async () => {
    const mock = open([item()])
    const panel = await openBell()

    await userEvent.click(panel.getByRole('button', { name: /^Randevunuz ertelendi\s*Yeni saat/ }))

    expect(await screen.findByRole('heading', { name: 'Randevularım' })).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Bildirim listesi' })).not.toBeInTheDocument()
    await waitFor(() => expect(patches(mock)).toEqual(['/api/v1/notifications/5/read']))
  })

  it('an assignment opens on the page of its person', async () => {
    open([ALERT], 'DEPO_SORUMLUSU', {
      'GET /api/v1/assignments/:id': { assignment_id: 8, person: { person_id: 21 } },
    })
    const panel = await openBell()

    await userEvent.click(panel.getByRole('button', { name: /^İade Gecikti\s*İade/ }))

    await waitFor(() => expect(window.location.pathname).toBe('/zimmet/kisiler/21'))
  })

  it('a fault opens its detail', async () => {
    open([item({ title: 'Arıza çözüldü', entity_type: 'fault_report', entity_id: 7 })], 'YONETICI')
    const panel = await openBell()

    await userEvent.click(panel.getByRole('button', { name: /^Arıza çözüldü\s*Yeni/ }))

    expect(await screen.findByRole('dialog', { name: 'Arıza 7' })).toBeInTheDocument()
  })

  it.each<[RoleName, string]>([
    ['YONETICI', '/randevular'],
    ['TEKNIK_PERSONEL', '/randevular'],
    ['DEPO_SORUMLUSU', '/ekipman-talepleri'],
  ])('a reservation opens the staff page for %s', async (role, path) => {
    open([item()], role)
    const panel = await openBell()

    await userEvent.click(panel.getByRole('button', { name: /^Randevunuz ertelendi\s*Yeni/ }))

    await waitFor(() => expect(window.location.pathname).toBe(path))
  })

  it.each<RoleName>(['YONETICI', 'TEKNIK_PERSONEL'])(
    'a subscription opens the staff page for %s',
    async (role) => {
      open([item({ entity_type: 'subscription' })], role, {
        'GET /api/v1/subscriptions': { items: [], total: 0, page: 1, page_size: 20 },
      })
      const panel = await openBell()

      await userEvent.click(panel.getByRole('button', { name: /^Randevunuz ertelendi\s*Yeni/ }))

      await waitFor(() => expect(window.location.pathname).toBe('/abonelikler'))
    },
  )

  it('no link when the role may not open the page', async () => {
    open([item({ entity_type: 'subscription' })], 'DEPO_SORUMLUSU')
    const panel = await openBell()

    expect(panel.getByText('Randevunuz ertelendi')).toBeInTheDocument()
    expect(panel.queryByRole('button', { name: /^Randevunuz ertelendi\s*Yeni/ })).toBeNull()
  })

  it('Escape and a click elsewhere close the list', async () => {
    open([item()])
    await openBell()
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('region', { name: 'Bildirim listesi' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /^Bildirimler/ })).toHaveFocus()

    await openBell()
    await userEvent.click(screen.getByRole('main'))
    expect(screen.queryByRole('region', { name: 'Bildirim listesi' })).not.toBeInTheDocument()
  })

  it('reports a failed update', async () => {
    open([item()], 'UYE', {
      'PATCH /api/v1/notifications/:id/read': apiError(404, 'NOT_FOUND', 'Bildirim bulunamadı.'),
    })
    const panel = await openBell()

    await userEvent.click(panel.getByRole('button', { name: 'Randevunuz ertelendi: okundu yap' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Bildirim bulunamadı.')
  })

  it('refreshes the list every 60 seconds', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    const mock = open([item()])
    await screen.findByRole('button', { name: 'Bildirimler (1 okunmamış)' })
    const count = () => mock.calls.filter((c) => c.path === '/api/v1/notifications').length
    expect(count()).toBe(1)

    await vi.advanceTimersByTimeAsync(61_000)

    expect(count()).toBe(2)
  })
})
