/**
 * "Yeni Abonelik" form: member search (shared SearchSelect, answered by mockApi at the real
 * /members path), the save actions and the fixed-hour preview are props or mocked network.
 * Isolated component tests, not end-to-end browser tests.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../shared/api/client'
import { mockApi } from '../../test/api-mock'
import { SubscriptionFormModal, type SubscriptionFormModalProps } from './SubscriptionFormModal'
import type { SlotCheck } from './types'

function member(user_id: number, full_name: string, is_active = true) {
  return {
    user_id,
    full_name,
    email: `${user_id}@test.local`,
    role: { role_id: 4, role_name: 'UYE' },
    is_active,
    locked_until: null,
    created_at: '2027-01-01T08:00:00Z',
    phone: '05320000000',
    person_id: user_id,
  }
}

const page = <T,>(items: T[]) => ({ items, total: items.length, page: 1, page_size: 20 })

function open(props: Partial<SubscriptionFormModalProps> = {}) {
  mockApi({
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
  return all
}

async function chooseMember() {
  await userEvent.type(screen.getByRole('combobox', { name: 'Üye' }), 'Elif')
  await userEvent.click(await screen.findByRole('option', { name: /Elif Şahin/ }))
}

async function fillDates(start: string, end: string) {
  await userEvent.type(screen.getByLabelText('Başlangıç tarihi'), start)
  await userEvent.type(screen.getByLabelText('Bitiş tarihi'), end)
}

const save = () => userEvent.click(screen.getByRole('button', { name: 'Aboneliği Oluştur' }))

async function fixedHour() {
  await userEvent.selectOptions(
    screen.getByRole('combobox', { name: 'Abonelik türü' }),
    'SABIT_SAAT',
  )
  await fillDates('05.01.2027', '26.01.2027')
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
    await fillDates('04.01.2027', '03.02.2027')
    await save()

    expect(props.onSubmit).toHaveBeenCalledWith({
      member_user_id: 9,
      subscription_type: 'SINIRSIZ',
      starts_on: '2027-01-04',
      ends_on: '2027-02-03',
    })
    expect(props.onClose).toHaveBeenCalledOnce()
  })

  it('asks for whole positive package hours and sends them as a number', async () => {
    const props = open()
    await chooseMember()
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Abonelik türü' }), 'PAKET')
    await fillDates('04.01.2027', '03.02.2027')

    await save()
    expect(await screen.findByText('Paket abonelikte aylık saat hakkı zorunludur.')).toBeVisible()
    await userEvent.type(screen.getByLabelText('Saat hakkı'), '0')
    await save()
    expect(
      await screen.findByText('Saat hakkı 1 veya daha büyük bir tam sayı olmalıdır.'),
    ).toBeVisible()
    expect(props.onSubmit).not.toHaveBeenCalled()

    await userEvent.clear(screen.getByLabelText('Saat hakkı'))
    await userEvent.type(screen.getByLabelText('Saat hakkı'), '8')
    await save()
    expect(props.onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ subscription_type: 'PAKET', package_hours: 8 }),
    )
  })

  it('checks the member and the period before sending', async () => {
    const props = open()

    await save()
    expect(await screen.findByText('Üye seçin.')).toBeVisible()
    await fillDates('03.02.2027', '04.01.2027')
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
    await fillDates('04.01.2027', '03.02.2027')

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
      ends_on: '2027-01-26',
      fixed_weekday: 1,
      fixed_start_time: '21:00:00',
    })
    await save()

    expect(props.onSubmitFixed).toHaveBeenCalledWith({
      member_user_id: 9,
      facility_id: 3,
      starts_on: '2027-01-05',
      ends_on: '2027-01-26',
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
    await userEvent.selectOptions(
      screen.getByRole('combobox', { name: 'Abonelik türü' }),
      'SABIT_SAAT',
    )
    await fillDates('05.01.2027', '26.01.2027')
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Alan' }), '3')
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Gün' }), '1')
    await userEvent.type(screen.getByLabelText('Başlangıç saati'), '21:30')

    expect(props.onPreview).not.toHaveBeenCalled()
  })
})
