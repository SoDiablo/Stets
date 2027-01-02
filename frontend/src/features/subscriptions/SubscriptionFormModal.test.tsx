/**
 * "Yeni Abonelik" form: member search (shared SearchSelect, answered by mockApi at the real
 * /members path), the save actions and the fixed-hour preview are props or mocked network.
 * Isolated component tests, not end-to-end browser tests.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../shared/api/client'
import { todayIso } from '../../shared/format'
import { mockApi } from '../../test/api-mock'
import { SubscriptionFormModal, type SubscriptionFormModalProps } from './SubscriptionFormModal'
import { plan } from './test-data'
import type { SlotCheck } from './types'

function member(user_id: number, full_name: string, is_active = true) {
  return {
    user_id,
    full_name,
    email: `${user_id}@test.local`,
    role: { role_id: 4, role_name: 'UYE' as const },
    is_active,
    locked_until: null,
    created_at: '2027-01-01T08:00:00Z',
    phone: '05320000000',
    person_id: user_id,
  }
}

const page = <T,>(items: T[]) => ({ items, total: items.length, page: 1, page_size: 20 })

const MONTHLY = plan()
const PACKAGE = plan({
  plan_id: 2,
  name: 'Paket 8 Saat',
  subscription_type: 'PAKET',
  package_hours: 8,
  price: '600.00',
})
const FIXED = plan({
  plan_id: 3,
  name: 'Sabit Saat (haftalık)',
  subscription_type: 'SABIT_SAAT',
  price: '800.00',
})
const CHOSEN_DATES = plan({
  plan_id: 4,
  name: 'Sınırsız (tarih seçerek)',
  duration_kind: 'SECILEN_TARIH',
})
const PLANS = [MONTHLY, PACKAGE, FIXED, CHOSEN_DATES]
/** What the mocked server answers as the end of a month from `starts_on`. */
const MONTH_END = '2027-02-03'

function open(props: Partial<SubscriptionFormModalProps> = {}) {
  const mock = mockApi({
    'GET /api/v1/subscription-plans': PLANS,
    'GET /api/v1/subscription-plans/:id/quote': ({ params, query }) => ({
      starts_on: query.get('starts_on'),
      ends_on: query.get('ends_on') || MONTH_END,
      days: 31,
      list_price: PLANS.find((item) => String(item.plan_id) === params.id)?.price,
    }),
    'GET /api/v1/members': page([member(9, 'Elif Şahin'), member(10, 'Elif Pasif', false)]),
    'GET /api/v1/reservations/members/:id': {
      user_id: 9,
      full_name: 'Elif Şahin',
      email: '9@test.local',
      phone: '05320000000',
      is_active: true,
      has_overdue_assignment: false,
      has_open_assignment_exception: false,
      subscriptions: [],
      makeup_hours: 0,
    },
  })
  const all: SubscriptionFormModalProps = {
    onClose: vi.fn(),
    onSubmit: vi.fn(() => Promise.resolve({})),
    onSubmitFixed: vi.fn(() => Promise.resolve({})),
    onPreview: vi.fn(() => Promise.resolve([])),
    areas: [{ facility_id: 3, name: 'Tenis Kortu 1' }],
    ...props,
  }
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <SubscriptionFormModal {...all} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return { ...all, mock }
}

async function chooseMember() {
  await userEvent.type(screen.getByRole('combobox', { name: 'Üye' }), 'Elif')
  await userEvent.click(await screen.findByRole('option', { name: /Elif Şahin/ }))
}

const choosePlan = async (name: RegExp) =>
  userEvent.click(await screen.findByRole('radio', { name }))

async function setDate(label: string, value: string) {
  await userEvent.clear(screen.getByLabelText(label))
  await userEvent.type(screen.getByLabelText(label), value)
}

/** A monthly plan: the start is typed, the end comes from the server. */
async function startOn(start: string) {
  await setDate('Başlangıç tarihi', start)
  await waitFor(() => expect(screen.getByLabelText('Bitiş tarihi')).toHaveValue('03.02.2027'))
}

const priceBlock = (name: RegExp) => within(screen.getByRole('group', { name }))

const save = () => userEvent.click(screen.getByRole('button', { name: 'Aboneliği Oluştur' }))

async function fixedHour() {
  await choosePlan(/Sabit Saat/)
  await startOn('05.01.2027')
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Alan' }), '3')
  await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Gün' }), '1')
  await userEvent.type(screen.getByLabelText('Başlangıç saati'), '21:00')
}

const week = (day: string, problem: string | null = null): SlotCheck => ({
  day,
  starts_at: `${day}T18:00:00Z`,
  ends_at: `${day}T19:00:00Z`,
  problem,
})

describe('Yeni Abonelik', () => {
  it('saves an unlimited subscription for the chosen active member', async () => {
    const props = open()

    await chooseMember()
    // Passive accounts are not offered.
    expect(screen.queryByRole('option', { name: /Elif Pasif/ })).toBeNull()
    expect(await screen.findByText('Kalan paket saati')).toBeInTheDocument() // member card
    await choosePlan(/Sınırsız Aylık/)
    await startOn('04.01.2027')
    await save()

    expect(props.onSubmit).toHaveBeenCalledWith({
      member_user_id: 9,
      plan_id: 1,
      subscription_type: 'SINIRSIZ',
      starts_on: '2027-01-04',
      ends_on: '2027-02-03',
    })
    expect(props.onClose).toHaveBeenCalledOnce()
  })

  it('starts today and shows the cards with Turkish prices', async () => {
    open()

    await screen.findByRole('radio', { name: /Paket 8 Saat/ })
    expect(screen.getAllByRole('radio')).toHaveLength(4)
    expect(screen.getByText('600,00 TL')).toBeVisible()
    expect(screen.getByText('8 saat · 1 ay')).toBeVisible()
    const [year, month, day] = todayIso().split('-')
    expect(screen.getByLabelText('Başlangıç tarihi')).toHaveValue(`${day}.${month}.${year}`)
  })

  it('takes the hours from the package plan, with a discount now and a price for the renewal', async () => {
    const props = open()
    await chooseMember()
    await choosePlan(/Paket 8 Saat/)
    await startOn('04.01.2027')

    const now = priceBlock(/Bu dönemin fiyatı/)
    await userEvent.type(now.getByLabelText('Bu üyeye özel fiyat (TL)'), '500')
    expect(now.getByText('Ödenecek:', { exact: false })).toHaveTextContent('Ödenecek: 500,00 TL')
    await userEvent.type(now.getByLabelText('İndirim (%)'), '10')
    expect(now.getByLabelText('Bu üyeye özel fiyat (TL)')).toHaveValue('') // only one applies
    expect(now.getByText('Ödenecek:', { exact: false })).toHaveTextContent('Ödenecek: 540,00 TL')
    await userEvent.type(screen.getByLabelText('Gerekçe (isteğe bağlı)'), 'Düzenli üye')
    const next = priceBlock(/Yenileme fiyatı/)
    expect(next.getByText('Ödenecek:', { exact: false })).toHaveTextContent('Ödenecek: 600,00 TL') // plan price, no discount
    await userEvent.type(next.getByLabelText('Bu üyeye özel fiyat (TL)'), '550,50')
    await save()

    expect(props.onSubmit).toHaveBeenCalledWith({
      member_user_id: 9,
      plan_id: 2,
      subscription_type: 'PAKET',
      package_hours: 8,
      starts_on: '2027-01-04',
      ends_on: '2027-02-03',
      discount_percent: '10',
      price_reason: 'Düzenli üye',
      renewal_price: '550.50',
    })
  })

  it('does not send a discount above 100', async () => {
    const props = open()
    await chooseMember()
    await choosePlan(/Sınırsız Aylık/)
    await startOn('04.01.2027')
    const now = priceBlock(/Bu dönemin fiyatı/)
    await userEvent.type(now.getByLabelText('İndirim (%)'), '150')
    await save()

    expect(now.getByText('İndirim 0 ile 100 arasında olmalıdır.')).toBeVisible()
    expect(props.onSubmit).not.toHaveBeenCalled()
  })

  it('lets staff change the automatic end by hand', async () => {
    const props = open()
    await chooseMember()
    await choosePlan(/Sınırsız Aylık/)
    await startOn('04.01.2027')
    await userEvent.click(screen.getByRole('button', { name: 'Tarihi elle değiştir' }))
    await setDate('Bitiş tarihi', '20.02.2027')
    await save()

    expect(props.onSubmit).toHaveBeenCalledWith(expect.objectContaining({ ends_on: '2027-02-20' }))
  })

  it('asks for the end of a plan with chosen dates', async () => {
    const props = open()
    await chooseMember()
    await choosePlan(/tarih seçerek/)
    await setDate('Başlangıç tarihi', '04.01.2027')
    await save()
    expect(await screen.findByText('Bitiş tarihi zorunludur.')).toBeVisible()

    await setDate('Bitiş tarihi', '18.01.2027')
    expect(await screen.findByText('31 gün')).toBeVisible()
    await save()
    expect(props.onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ plan_id: 4, ends_on: '2027-01-18' }),
    )
  })

  it('warns about an overlapping subscription and saves it after a second click', async () => {
    const onSubmit = vi
      .fn()
      .mockRejectedValueOnce(
        new ApiError(409, {
          code: 'CONFLICT',
          message: 'Üyenin bu tarihlerde aynı türde aboneliği var.',
          details: { overlapping_subscription_ids: [4] },
        }),
      )
      .mockResolvedValueOnce({})
    open({ onSubmit })
    await chooseMember()
    await choosePlan(/Sınırsız Aylık/)
    await startOn('04.01.2027')
    await save()

    expect(await screen.findByText(/aynı türde aboneliği var/)).toBeVisible()
    await userEvent.click(screen.getByRole('button', { name: 'Yine de Oluştur' }))
    expect(onSubmit).toHaveBeenLastCalledWith(expect.objectContaining({ confirm_overlap: true }))
    expect(onSubmit.mock.calls[0][0]).not.toHaveProperty('confirm_overlap')
  })

  it('needs no search for a member who was just created', async () => {
    const props = open({ member: member(12, 'Yeni Üye') })
    expect(screen.queryByRole('combobox', { name: 'Üye' })).toBeNull()
    await choosePlan(/Sınırsız Aylık/)
    await startOn('04.01.2027')
    await save()
    expect(props.onSubmit).toHaveBeenCalledWith(expect.objectContaining({ member_user_id: 12 }))
  })

  it('checks the member and the period before sending', async () => {
    const props = open()

    await save()
    expect(await screen.findByText('Üye seçin.')).toBeVisible()
    expect(screen.getByText('Bir abonelik planı seçin.')).toBeVisible()
    await choosePlan(/tarih seçerek/)
    await setDate('Başlangıç tarihi', '03.02.2027')
    await setDate('Bitiş tarihi', '04.01.2027')
    await save()
    expect(await screen.findByText('Bitiş tarihi başlangıç tarihinden önce olamaz.')).toBeVisible()
    expect(props.onSubmit).not.toHaveBeenCalled()
  })

  it('shows the server field errors and other failures', async () => {
    const onSubmit = vi
      .fn()
      .mockRejectedValueOnce(
        new ApiError(400, {
          code: 'VALIDATION_ERROR',
          message: 'Girilen bilgiler geçersiz.',
          details: { fields: { member_user_id: 'Pasif üye hesabına abonelik tanımlanamaz.' } },
        }),
      )
      .mockRejectedValueOnce(
        new ApiError(500, { code: 'INTERNAL_ERROR', message: 'Beklenmeyen bir hata oluştu.' }),
      )
    const props = open({ onSubmit })
    await chooseMember()
    await choosePlan(/Sınırsız Aylık/)
    await startOn('04.01.2027')

    await save()
    expect(await screen.findByText('Pasif üye hesabına abonelik tanımlanamaz.')).toBeVisible()
    await save()
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Abonelik oluşturulamadı.')
    expect(props.onClose).not.toHaveBeenCalled()
  })

  it('opens a fixed-hour subscription after a clean preview', async () => {
    const days = ['2027-01-05', '2027-01-12', '2027-01-19', '2027-01-26']
    const props = open({ onPreview: vi.fn(() => Promise.resolve(days.map((day) => week(day)))) })
    await chooseMember()
    await fixedHour()

    const preview = within(await screen.findByRole('region', { name: 'Sabit saat önizlemesi' }))
    expect(await preview.findAllByText('Uygun')).toHaveLength(4)
    expect(props.onPreview).toHaveBeenLastCalledWith({
      facility_id: 3,
      starts_on: '2027-01-05',
      ends_on: '2027-02-03',
      fixed_weekday: 1,
      fixed_start_time: '21:00:00',
    })
    await save()

    expect(props.onSubmitFixed).toHaveBeenCalledWith({
      member_user_id: 9,
      plan_id: 3,
      facility_id: 3,
      starts_on: '2027-01-05',
      ends_on: '2027-02-03',
      fixed_weekday: 1,
      fixed_start_time: '21:00:00',
    })
    expect(props.onSubmit).not.toHaveBeenCalled()
  })

  it('cannot be saved while a week is taken, and lists it', async () => {
    const props = open({
      onPreview: vi.fn(() =>
        Promise.resolve([week('2027-01-05'), week('2027-01-12', 'Saat dolu'), week('2027-01-19')]),
      ),
    })
    await chooseMember()
    await fixedHour()

    expect(await screen.findByText('Saat dolu')).toBeVisible()
    expect(screen.getByRole('button', { name: 'Aboneliği Oluştur' })).toBeDisabled()
    expect(props.onSubmitFixed).not.toHaveBeenCalled()
  })

  it('does not count past weeks as conflicts', async () => {
    open({
      onPreview: vi.fn(() =>
        Promise.resolve([week('2026-12-29', 'Geçmiş saat'), week('2027-01-05')]),
      ),
    })
    await chooseMember()
    await fixedHour()

    expect(await screen.findByText('Geçmiş haftalar için randevu oluşturulmaz.')).toBeVisible()
    expect(screen.getByRole('button', { name: 'Aboneliği Oluştur' })).toBeEnabled()
  })

  it('refuses a start time that is not on the hour', async () => {
    const props = open()
    await chooseMember()
    await choosePlan(/Sabit Saat/)
    await startOn('05.01.2027')
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Alan' }), '3')
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Gün' }), '1')
    await userEvent.type(screen.getByLabelText('Başlangıç saati'), '21:30')

    expect(props.onPreview).not.toHaveBeenCalled()
  })
})
