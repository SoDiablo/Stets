import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { apiError, mockApi, type ApiCall, type RouteHandler } from '../../test/api-mock'

type Role = 'YONETICI' | 'DEPO_SORUMLUSU' | 'TEKNIK_PERSONEL'

// The page is loaded lazily (one chunk per screen); under a parallel test run the first load can
// take longer than the default 1 s, so the first wait for it gets more time.
const PAGE_LOAD = { timeout: 5000 }
const ROLE_IDS: Record<Role, number> = { YONETICI: 1, DEPO_SORUMLUSU: 2, TEKNIK_PERSONEL: 3 }

const DETAIL = {
  facility_id: 7,
  name: 'Ana Saha',
  facility_type: 'Futbol Sahası',
  surface_type: 'Doğal Çim',
  location: 'Kuzey Blok',
  capacity: 22,
  status: 'ARIZALI',
  last_maintenance_date: '2026-10-25',
  next_maintenance_date: '2026-11-15',
  open_fault_count: 1,
}

const HISTORY = {
  items: [
    {
      history_id: 2,
      facility_id: 7,
      old_status: 'ACIK',
      new_status: 'ARIZALI',
      reason: 'Kale direği kırık',
      changed_by: 3,
      changed_by_name: 'Ahmet Demir',
      changed_at: '2026-11-03T09:15:00Z',
    },
    {
      history_id: 1,
      facility_id: 7,
      old_status: 'BAKIMDA',
      new_status: 'ACIK',
      reason: 'Bakım bitti',
      changed_by: 1,
      changed_by_name: 'Zeynep Arslan',
      changed_at: '2026-11-01T07:00:00Z',
    },
  ],
  total: 2,
  page: 1,
  page_size: 20,
}

function openDetail(role: Role = 'YONETICI', routes: Record<string, unknown> = {}, id = 7) {
  const api = mockApi({
    'GET /api/v1/auth/me': {
      user_id: 1,
      full_name: 'Zeynep Arslan',
      email: 'kullanici@stets.local',
      role: { role_id: ROLE_IDS[role], role_name: role },
    },
    'GET /api/v1/facilities/:id': DETAIL,
    'GET /api/v1/facilities/:id/status-history': HISTORY,
    ...(routes as Record<string, RouteHandler>),
  })
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', `/sahalar/${id}`)
  render(<App />)
  return api
}

describe('Saha Detay (9.5)', () => {
  it('shows the facility card and the Genel Bilgiler tab', async () => {
    openDetail()

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Ana Saha' }, PAGE_LOAD),
    ).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: 'Konum' })).toHaveTextContent(
      'Saha YönetimiSaha Detayları',
    )
    expect(screen.getByText('Arızalı')).toBeInTheDocument()
    expect(screen.getByText('Doğal Çim')).toBeInTheDocument()
    expect(screen.getByText('22 kişi')).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Genel Bilgiler' })).toHaveAttribute(
      'aria-selected',
      'true',
    )
    expect(screen.getByText('25.10.2026')).toBeInTheDocument()
    expect(screen.getByText('15.11.2026')).toBeInTheDocument()
    // Yönetici: both actions.
    expect(screen.getByRole('button', { name: 'Düzenle' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Durumu Değiştir' })).toBeInTheDocument()
  })

  it('Durum Geçmişi lists old and new status, reason, user and time (FR-25)', async () => {
    const api = openDetail('DEPO_SORUMLUSU')
    await screen.findByRole('heading', { level: 1, name: 'Ana Saha' }, PAGE_LOAD)

    await userEvent.click(screen.getByRole('tab', { name: 'Durum Geçmişi' }))

    const history = await screen.findByRole('table', { name: 'Durum geçmişi' })
    const rows = within(history).getAllByRole('row').slice(1)
    expect(within(rows[0]).getByText('Kale direği kırık')).toBeInTheDocument()
    expect(within(rows[0]).getByText('Ahmet Demir')).toBeInTheDocument()
    expect(within(rows[0]).getByText('03.11.2026 12:15')).toBeInTheDocument()
    expect(within(rows[0]).getByText('Kullanıma Açık')).toBeInTheDocument()
    expect(within(rows[0]).getByText('Arızalı')).toBeInTheDocument()
    expect(within(rows[1]).getByText('Bakımda')).toBeInTheDocument()
    expect(api.calls.some((call) => call.path === '/api/v1/facilities/7/status-history')).toBe(true)
  })

  it('an empty history says so', async () => {
    openDetail('YONETICI', {
      'GET /api/v1/facilities/:id/status-history': { items: [], total: 0, page: 1, page_size: 20 },
    })
    await screen.findByRole('heading', { level: 1, name: 'Ana Saha' }, PAGE_LOAD)

    await userEvent.click(screen.getByRole('tab', { name: 'Durum Geçmişi' }))

    expect(await screen.findByText('Durum değişikliği yok')).toBeInTheDocument()
  })

  it('Depo Sorumlusu only reads: no Durumu Değiştir, no Düzenle', async () => {
    openDetail('DEPO_SORUMLUSU')
    await screen.findByRole('heading', { level: 1, name: 'Ana Saha' }, PAGE_LOAD)
    expect(screen.queryByRole('button', { name: 'Durumu Değiştir' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Düzenle' })).not.toBeInTheDocument()
  })

  it('Teknik Personel can open Durumu Değiştir but not Düzenle', async () => {
    openDetail('TEKNIK_PERSONEL')
    await screen.findByRole('heading', { level: 1, name: 'Ana Saha' }, PAGE_LOAD)

    expect(screen.queryByRole('button', { name: 'Düzenle' })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Durumu Değiştir' }))
    const dialog = await screen.findByRole('dialog', { name: 'Durumu Değiştir' })
    expect(dialog).toHaveTextContent('şu anki durum: Arızalı')
  })

  it('reopening refreshes the page after a successful change', async () => {
    let status = 'ARIZALI'
    const api = openDetail('YONETICI', {
      'GET /api/v1/facilities/:id': () => ({ ...DETAIL, status }),
      'POST /api/v1/facilities/:id/status': ({ body }: ApiCall) => {
        status = (body as { status: string }).status
        return { ...DETAIL, status }
      },
    })
    await screen.findByRole('heading', { level: 1, name: 'Ana Saha' }, PAGE_LOAD)

    await userEvent.click(screen.getByRole('button', { name: 'Durumu Değiştir' }))
    const dialog = await screen.findByRole('dialog', { name: 'Durumu Değiştir' })
    await userEvent.selectOptions(within(dialog).getByLabelText('Yeni durum'), 'ACIK')
    await userEvent.type(within(dialog).getByLabelText('Gerekçe'), 'Onarıldı')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Durumu Değiştir' }))

    expect(
      await screen.findByText('Ana Saha durumu değiştirildi: Kullanıma Açık.'),
    ).toBeInTheDocument()
    await waitFor(() =>
      expect(
        api.calls.filter((call) => call.method === 'GET' && call.path === '/api/v1/facilities/7'),
      ).toHaveLength(2),
    )
  })

  it("Planlanan Bakımlar lists this facility's plans; Teknik Personel can add one (FR-27)", async () => {
    const api = openDetail('TEKNIK_PERSONEL', {
      'GET /api/v1/maintenance-plans': {
        items: [
          {
            plan_id: 4,
            facility_id: 7,
            facility_name: 'Ana Saha',
            maintenance_type: 'BICME',
            period_days: 7,
            last_date: '2026-12-02',
            next_date: '2026-12-09',
            is_active: true,
            due_state: 'BAKIM_YAKLASIYOR',
          },
        ],
        total: 1,
        page: 1,
        page_size: 20,
      },
    })
    await screen.findByRole('heading', { level: 1, name: 'Ana Saha' }, PAGE_LOAD)

    await userEvent.click(screen.getByRole('tab', { name: 'Planlanan Bakımlar' }))

    const table = await screen.findByRole('table', { name: 'Bakım planları' })
    expect(within(table).getByText('Biçme')).toBeInTheDocument()
    expect(within(table).getByText('Bakım Yaklaşıyor')).toBeInTheDocument()
    expect(within(table).queryByText('Ana Saha')).not.toBeInTheDocument() // no Saha column here
    const call = api.calls.find((item) => item.path === '/api/v1/maintenance-plans')
    expect(call?.query.get('facility_id')).toBe('7')

    await userEvent.click(screen.getByRole('button', { name: 'Bakım Planı Ekle' }))
    const dialog = await screen.findByRole('dialog', { name: 'Bakım Planı Ekle' })
    expect(dialog).toHaveTextContent('Saha: Ana Saha')
    expect(within(dialog).queryByLabelText('Saha')).not.toBeInTheDocument()
  })

  it('Depo Sorumlusu does not see Planlanan Bakımlar (plans are Yönetici/Teknik only)', async () => {
    openDetail('DEPO_SORUMLUSU')
    await screen.findByRole('heading', { level: 1, name: 'Ana Saha' }, PAGE_LOAD)

    expect(screen.queryByRole('tab', { name: 'Planlanan Bakımlar' })).not.toBeInTheDocument()
  })

  it('an unknown facility shows "Saha bulunamadı"', async () => {
    openDetail(
      'YONETICI',
      { 'GET /api/v1/facilities/:id': apiError(404, 'NOT_FOUND', 'Saha bulunamadı.') },
      99,
    )

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Saha bulunamadı' }, PAGE_LOAD),
    ).toBeInTheDocument()
  })
})
