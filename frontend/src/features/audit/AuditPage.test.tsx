import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { App } from '../../app/App'
import { apiError, mockApi } from '../../test/api-mock'
import type { AuditLog } from './api'
import { actionKind, actionLabel, detailParts, entityText } from './audit-labels'

const SESSION = {
  user_id: 1,
  full_name: 'Ayşe Yılmaz',
  email: 'yonetici@stets.local',
  role: { role_id: 1, role_name: 'YONETICI' },
}

function log(overrides: Partial<AuditLog>): AuditLog {
  return {
    audit_id: 1,
    user_id: 1,
    user_name: 'Ayşe Yılmaz',
    user_role: 'YONETICI',
    action: 'LOGIN_SUCCESS',
    entity_type: 'user',
    entity_id: 1,
    details: null,
    ip_address: '127.0.0.1',
    created_at: '2026-12-14T10:00:00Z',
    entity_label: 'Ayşe Yılmaz',
    ...overrides,
  }
}

const ROWS: AuditLog[] = [
  log({ audit_id: 1 }),
  log({
    audit_id: 2,
    user_id: null,
    user_name: null,
    user_role: null,
    action: 'LOGIN_FAILED',
    entity_id: null,
    entity_label: null,
    details: { email: 'yonetici@stets.local', reason: 'UNKNOWN_EMAIL' },
  }),
  log({
    audit_id: 3,
    action: 'STOCK_MOVEMENT_CREATED',
    entity_type: 'stock_movement',
    entity_id: 20,
    entity_label: null,
    details: { fault_id: 2, quantity: 1, equipment_id: 3, movement_type: 'HURDA' },
  }),
  log({
    audit_id: 4,
    action: 'EQUIPMENT_UPDATED',
    entity_type: 'equipment',
    entity_id: 3,
    entity_label: null,
    details: { min_stock: { old: 2, new: 5 } },
  }),
]

const LOGS = { items: ROWS, total: 45, page: 1, page_size: 20 }
const USERS = {
  items: [
    { user_id: 1, full_name: 'Ayşe Yılmaz' },
    { user_id: 2, full_name: 'Ahmet Demir' },
  ],
  total: 2,
  page: 1,
  page_size: 100,
}

const page = <Row,>(items: Row[]) => ({ items, total: items.length, page: 1, page_size: 100 })

/** The name lists the screen reads (products, persons, pitches, categories). */
const NAME_ROUTES = {
  'GET /api/v1/persons': page([{ person_id: 4, full_name: 'Can Kaya' }]),
  'GET /api/v1/equipment': page([{ equipment_id: 3, name: 'Futbol Topu' }]),
  'GET /api/v1/facilities': page([{ facility_id: 1, name: 'Ana Saha' }]),
  'GET /api/v1/categories': [{ category_id: 2, category_name: 'Toplar' }],
}

const NAMES = {
  user: { 2: 'Ahmet Demir' },
  person: { 4: 'Can Kaya' },
  equipment: { 3: 'Futbol Topu' },
  facility: { 1: 'Ana Saha' },
  category: { 2: 'Toplar' },
}

function openAudit() {
  window.localStorage.setItem('stets.v1.hadSession', '1')
  window.history.replaceState(null, '', '/denetim')
  return render(<App />)
}

function lastListQuery(api: ReturnType<typeof mockApi>) {
  return api.calls.filter((call) => call.path === '/api/v1/audit-logs').at(-1)?.query
}

describe('Denetim Kayıtları (UI-2)', () => {
  it('names the system for what a scheduled job did (P3-H4)', async () => {
    const row = log({
      audit_id: 9,
      user_id: null,
      user_name: null,
      user_role: null,
      action: 'ACCESS_ENTRY_CLOSED',
    })
    mockApi({
      'GET /api/v1/auth/me': SESSION,
      'GET /api/v1/audit-logs': page([row]),
      'GET /api/v1/users': USERS,
      ...NAME_ROUTES,
    })
    openAudit()

    const table = await screen.findByRole('table', { name: 'Denetim kayıtları' })
    expect(within(table).getByText('Sistem')).toBeInTheDocument()
    expect(within(table).getByText('Çıkış okutulmadan yapıldı')).toBeInTheDocument()
  })

  it('shows Turkish badges, names and key/value details, never raw JSON', async () => {
    const api = mockApi({
      'GET /api/v1/auth/me': SESSION,
      'GET /api/v1/audit-logs': LOGS,
      'GET /api/v1/users': USERS,
      ...NAME_ROUTES,
    })
    openAudit()

    const table = await screen.findByRole('table', { name: 'Denetim kayıtları' })
    // Turkish action label; the English code only as tooltip
    const badge = within(table).getByText('Stok hareketi oluşturuldu')
    expect(badge.closest('[title]')).toHaveAttribute('title', 'STOCK_MOVEMENT_CREATED')
    expect(within(table).queryByText('STOCK_MOVEMENT_CREATED')).not.toBeInTheDocument()
    expect(within(table).queryByText('LOGIN_SUCCESS')).not.toBeInTheDocument()
    // names instead of "user #1" and bare ids
    expect(within(table).getByText('Stok hareketi #20')).toBeInTheDocument()
    expect(within(table).getByRole('link', { name: 'Futbol Topu' })).toHaveAttribute(
      'href',
      '/stok/urunler/3',
    )
    expect(within(table).queryByText(/user #/)).not.toBeInTheDocument()
    expect(within(table).getAllByText('Bilinmeyen kullanıcı')).toHaveLength(1)
    // details as key/value pairs
    expect(table).toHaveTextContent('Ekipman: Futbol Topu')
    expect(table).toHaveTextContent('Hareket: Hurda')
    expect(table).toHaveTextContent('Neden: Kayıtlı olmayan e-posta')
    expect(table).toHaveTextContent('Minimum stok: 2 → 5')
    expect(table.textContent).not.toMatch(/[{}]|"\w+":/)
    // a visually hidden caption, shared pagination of 20
    expect(screen.getByRole('navigation', { name: 'Sayfa numaraları' })).toHaveTextContent(
      '45 kayıttan 1–20 gösteriliyor',
    )
    expect(lastListQuery(api)?.get('page_size')).toBe('20')
    expect(api.unhandled).toEqual([])
  })

  it('sends the action, user and date filters to the API and clears them', async () => {
    const api = mockApi({
      'GET /api/v1/auth/me': SESSION,
      'GET /api/v1/audit-logs': LOGS,
      'GET /api/v1/users': USERS,
      ...NAME_ROUTES,
    })
    openAudit()
    await screen.findByRole('table', { name: 'Denetim kayıtları' })
    const user = userEvent.setup()

    await user.selectOptions(screen.getByRole('combobox', { name: 'İşlem' }), 'Giriş başarısız')
    await waitFor(() => expect(lastListQuery(api)?.get('action')).toBe('LOGIN_FAILED'))

    const userSelect = screen.getByRole('combobox', { name: 'Kullanıcı' })
    await waitFor(() => expect(within(userSelect).getByText('Ahmet Demir')).toBeInTheDocument())
    await user.selectOptions(userSelect, 'Ahmet Demir')
    await waitFor(() => expect(lastListQuery(api)?.get('user_id')).toBe('2'))

    await user.type(screen.getByLabelText('Başlangıç tarihi'), '2026-12-01')
    await user.type(screen.getByLabelText('Bitiş tarihi'), '2026-12-14')
    await waitFor(() => {
      expect(lastListQuery(api)?.get('date_from')).toBe('2026-12-01T00:00:00+03:00')
      expect(lastListQuery(api)?.get('date_to')).toBe('2026-12-14T23:59:59+03:00')
    })

    await user.click(screen.getByRole('button', { name: 'Temizle' }))
    await waitFor(() => {
      const query = lastListQuery(api)
      expect(query?.get('action')).toBeNull()
      expect(query?.get('user_id')).toBeNull()
      expect(query?.get('date_from')).toBeNull()
    })
    expect(screen.getByRole('button', { name: 'Temizle' })).toBeDisabled()
  })

  it('asks for the next page', async () => {
    const api = mockApi({
      'GET /api/v1/auth/me': SESSION,
      'GET /api/v1/audit-logs': LOGS,
      'GET /api/v1/users': USERS,
      ...NAME_ROUTES,
    })
    openAudit()
    await screen.findByRole('table', { name: 'Denetim kayıtları' })

    await userEvent.click(screen.getByRole('button', { name: 'Sonraki sayfa' }))

    await waitFor(() => expect(lastListQuery(api)?.get('page')).toBe('2'))
  })

  it.each(['DEPO_SORUMLUSU', 'TEKNIK_PERSONEL'] as const)('hides the menu for %s', async (role) => {
    mockApi({
      'GET /api/v1/auth/me': {
        ...SESSION,
        role: { role_id: role === 'DEPO_SORUMLUSU' ? 2 : 3, role_name: role },
      },
      'GET /api/v1/audit-logs': apiError(403, 'FORBIDDEN', 'Yetkiniz yok.'),
      'GET /api/v1/users': apiError(403, 'FORBIDDEN', 'Yetkiniz yok.'),
    })
    openAudit()
    await screen.findByRole('heading', { name: 'Bu sayfaya erişim yetkiniz yok' })
    expect(screen.queryByRole('link', { name: 'Denetim Kayıtları' })).not.toBeInTheDocument()
  })
})

describe('audit labels', () => {
  it('gives each action family its colour', () => {
    expect(actionKind({ action: 'LOGIN_SUCCESS', details: null })).toBe('neutral')
    expect(actionKind({ action: 'LOGIN_FAILED', details: null })).toBe('danger')
    expect(actionKind({ action: 'ACCOUNT_LOCKED', details: null })).toBe('danger')
    expect(
      actionKind({ action: 'STOCK_MOVEMENT_CREATED', details: { movement_type: 'GIRIS' } }),
    ).toBe('stock')
    expect(
      actionKind({ action: 'STOCK_MOVEMENT_CREATED', details: { movement_type: 'HURDA' } }),
    ).toBe('scrap')
    expect(actionKind({ action: 'FAULT_SCRAPPED', details: null })).toBe('scrap')
    expect(actionKind({ action: 'ASSIGNMENT_CREATED', details: null })).toBe('assignment')
    expect(actionKind({ action: 'FACILITY_STATUS_CHANGED', details: null })).toBe('status')
  })

  it('names records in Turkish and links the ones with a page', () => {
    expect(
      entityText(log({ entity_type: 'assignment', entity_id: 7, entity_label: null })),
    ).toEqual({ text: 'Zimmet #7' })
    expect(
      entityText(log({ entity_type: 'fault_report', entity_id: 2, entity_label: null })),
    ).toEqual({ text: 'Arıza #2' })
    expect(
      entityText(log({ entity_type: 'person', entity_id: 4, entity_label: null }), NAMES),
    ).toEqual({ text: 'Can Kaya', to: '/zimmet/kisiler/4' })
    expect(entityText(log({}))).toEqual({ text: 'Ayşe Yılmaz' })
    // without entity_label the user's name comes from the Kullanıcı list
    expect(entityText(log({ entity_id: 2, entity_label: null }), NAMES)).toEqual({
      text: 'Ahmet Demir',
    })
    expect(entityText(log({ entity_id: 9, entity_label: null }), NAMES)).toEqual({
      text: 'Kullanıcı #9',
    })
  })

  it('turns details into Turkish key/value parts', () => {
    const text = (row: AuditLog) =>
      detailParts(row, NAMES).map((part) => `${part.label}: ${part.value}`)

    expect(
      text(
        log({
          action: 'FACILITY_STATUS_CHANGED',
          details: { old: 'ACIK', new: 'BAKIMDA', reason: 'Çim bakımı' },
        }),
      ),
    ).toEqual(['Durum: Kullanıma Açık → Bakımda', 'Neden: Çim bakımı'])
    expect(
      text(
        log({
          action: 'ASSIGNMENT_EXCEPTION_GRANTED',
          details: { person_id: 4, reason: 'Maç günü' },
        }),
      ),
    ).toEqual(['Kişi: Can Kaya', 'Neden: Maç günü'])
    expect(text(log({ details: { is_active: false, assignment_id: 7 } }))).toEqual([
      'Durum: Pasif',
      'Zimmet: #7',
    ])
    expect(text(log({ details: { something_new: 'x' } }))).toEqual(['something_new: x'])
    // an id without a known name stays a number
    expect(text(log({ details: { equipment_id: 99 } }))).toEqual(['Ekipman: #99'])
    expect(text(log({ details: { category_id: 2 } }))).toEqual(['Kategori: Toplar'])
    expect(text(log({ details: null }))).toEqual([])
  })

  describe('SUBSCRIPTION_CREATED (P3-L1)', () => {
    const text = (details: Record<string, unknown>) =>
      detailParts(
        log({
          action: 'SUBSCRIPTION_CREATED',
          entity_type: 'subscription',
          entity_id: 25,
          entity_label: null,
          details,
        }),
        NAMES,
      ).map((part) => `${part.label}: ${part.value}`)
    // What the backend writes: every field, the ones of other types null.
    const base = {
      member_user_id: 2,
      subscription_type: 'SINIRSIZ',
      starts_on: '2027-01-02',
      ends_on: '2027-02-01',
      package_hours: null,
      facility_id: null,
      fixed_weekday: null,
      fixed_start_time: null,
    }

    it('shows a Sınırsız subscription without the empty package and fixed-hour fields', () => {
      expect(text(base)).toEqual([
        'Üye: Ahmet Demir',
        'Abonelik türü: Sınırsız Aylık',
        'Başlangıç: 02.01.2027',
        'Bitiş: 01.02.2027',
      ])
    })

    it('shows a Paket subscription with its hours', () => {
      expect(text({ ...base, subscription_type: 'PAKET', package_hours: 8 })).toEqual([
        'Üye: Ahmet Demir',
        'Abonelik türü: Paket',
        'Başlangıç: 02.01.2027',
        'Bitiş: 01.02.2027',
        'Paket saati: 8',
      ])
    })

    it('shows a Sabit Saat subscription with area, Turkish weekday and time; 0 is Pazartesi', () => {
      const fixed = {
        ...base,
        member_user_id: 7,
        subscription_type: 'SABIT_SAAT',
        facility_id: 1,
        fixed_weekday: 1,
        fixed_start_time: '21:00:00',
      }
      expect(text(fixed)).toEqual([
        'Üye: #7',
        'Abonelik türü: Sabit Saat',
        'Başlangıç: 02.01.2027',
        'Bitiş: 01.02.2027',
        'Alan: Ana Saha',
        'Gün: Salı',
        'Saat: 21:00',
      ])
      expect(text({ ...fixed, fixed_weekday: 0 })).toContain('Gün: Pazartesi')
      // a zero is a value, not an empty field
      expect(text({ ...base, subscription_type: 'PAKET', package_hours: 0 })).toContain(
        'Paket saati: 0',
      )
    })

    it('keeps the form order when the stored JSON comes back with sorted keys', () => {
      // MySQL returns JSON object keys sorted
      const sorted = {
        ends_on: '2027-02-01',
        facility_id: null,
        fixed_start_time: null,
        fixed_weekday: null,
        member_user_id: 2,
        package_hours: 8,
        starts_on: '2027-01-02',
        subscription_type: 'PAKET',
      }
      expect(text(sorted)).toEqual([
        'Üye: Ahmet Demir',
        'Abonelik türü: Paket',
        'Başlangıç: 02.01.2027',
        'Bitiş: 01.02.2027',
        'Paket saati: 8',
      ])
    })

    it('leaves the other actions as they were', () => {
      expect(
        detailParts(log({ details: { facility_id: 1, note: null } }), NAMES).map(
          (part) => `${part.label}: ${part.value}`,
        ),
      ).toEqual(['Saha: Ana Saha', 'Not: —'])
    })
  })

  it('shows a subscription payment as a Turkish status change (P3-L2)', () => {
    const row = log({
      action: 'SUBSCRIPTION_PAYMENT_MARKED',
      entity_type: 'subscription',
      entity_id: 25,
      entity_label: null,
      details: { old: 'ODEME_BEKLENIYOR', new: 'ODENDI', member: 'Elif Şahin' },
    })

    expect(actionLabel(row.action)).toBe('Abonelik ödemesi alındı')
    expect(actionKind(row)).toBe('status')
    expect(detailParts(row).map((part) => `${part.label}: ${part.value}`)).toEqual([
      'Ödeme: Ödeme bekleniyor → Ödendi',
      'Üye: Elif Şahin',
    ])
  })

  it("shows the member's renewal request in Turkish (P3-L3)", () => {
    const row = log({
      action: 'SUBSCRIPTION_RENEWAL_REQUESTED',
      entity_type: 'subscription',
      entity_id: 7,
      entity_label: null,
      // in the order MySQL returns the stored JSON keys
      details: {
        member: 'Elif Şahin',
        ends_on: '2027-03-02',
        starts_on: '2027-02-01',
        new_subscription_id: 31,
      },
    })

    expect(actionLabel(row.action)).toBe('Abonelik yenileme talebi')
    expect(detailParts(row).map((part) => `${part.label}: ${part.value}`)).toEqual([
      'Üye: Elif Şahin',
      'Başlangıç: 01.02.2027',
      'Bitiş: 02.03.2027',
      'Yeni dönem: #31',
    ])
  })

  it('shows the automatic subscription closing in Turkish (P3-L3)', () => {
    const row = log({
      user_id: null,
      user_name: null,
      user_role: null,
      action: 'SUBSCRIPTION_CLOSED',
      entity_type: 'subscription',
      entity_id: 25,
      entity_label: null,
      details: {
        member: 'Elif Şahin',
        grace_ends_on: '2027-03-09',
        reason: 'Ek süre içinde yenilenmedi.',
        released_reservations: 0,
      },
    })

    expect(actionLabel(row.action)).toBe('Abonelik kapandı')
    expect(detailParts(row).map((part) => `${part.label}: ${part.value}`)).toEqual([
      'Üye: Elif Şahin',
      'Ek süre sonu: 09.03.2027',
      'Neden: Ek süre içinde yenilenmedi.',
      'Serbest kalan randevu: 0',
    ])
  })
})
