/**
 * Isolated component tests of "Yeni Abonelik": the member search, the facilities and the save
 * action are props here (no real API yet). Not an end-to-end browser test.
 */
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { ApiError } from '../../shared/api/client'
import {
  SubscriptionFormModal,
  type MemberSearch,
  type SubscriptionFormModalProps,
} from './SubscriptionFormModal'
import type { SubscriptionCreateBody } from './types'

const MEMBERS = [
  { user_id: 9, full_name: 'Elif Şahin', email: 'elif@test.local' },
  { user_id: 12, full_name: 'Elif Kaya', email: 'kaya@test.local' },
]

/** Answers every member search at once with MEMBERS, like a container would. */
function Harness(props: Partial<SubscriptionFormModalProps>) {
  const [members, setMembers] = useState<MemberSearch | null>(null)
  return (
    <SubscriptionFormModal
      onClose={vi.fn()}
      onSubmit={vi.fn()}
      facilities={[{ facility_id: 3, name: 'Tenis Kortu 1' }]}
      members={members}
      onMemberSearch={(query) => setMembers({ query, state: 'success', options: MEMBERS })}
      {...props}
    />
  )
}

async function chooseMember() {
  await userEvent.type(screen.getByRole('searchbox', { name: 'Üye ara' }), 'Elif')
  const select = screen.getByRole('combobox', { name: 'Üye' })
  await within(select).findByRole('option', { name: 'Elif Şahin · elif@test.local' })
  await userEvent.selectOptions(select, '9')
}

async function fillDates(start: string, end: string) {
  await userEvent.type(screen.getByLabelText('Başlangıç tarihi'), start)
  await userEvent.type(screen.getByLabelText('Bitiş tarihi'), end)
}

const save = () => userEvent.click(screen.getByRole('button', { name: 'Aboneliği Oluştur' }))

describe('Yeni Abonelik', () => {
  it('saves an unlimited subscription and closes', async () => {
    const onSubmit = vi.fn<(body: SubscriptionCreateBody) => Promise<unknown>>(() =>
      Promise.resolve({}),
    )
    const onClose = vi.fn()
    render(<Harness onSubmit={onSubmit} onClose={onClose} />)

    await chooseMember()
    await fillDates('2027-01-04', '2027-02-03')
    await save()

    expect(onSubmit).toHaveBeenCalledWith({
      member_user_id: 9,
      subscription_type: 'SINIRSIZ',
      starts_on: '2027-01-04',
      ends_on: '2027-02-03',
    })
    expect(onClose).toHaveBeenCalledOnce()
  })

  it('asks for package hours only for a package and sends them as a number', async () => {
    const onSubmit = vi.fn(() => Promise.resolve({}))
    render(<Harness onSubmit={onSubmit} />)
    expect(screen.queryByLabelText('Saat hakkı')).not.toBeInTheDocument()

    await chooseMember()
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Abonelik türü' }), 'PAKET')
    await fillDates('2027-01-04', '2027-02-03')
    await save()
    expect(await screen.findByText('Paket abonelikte aylık saat hakkı zorunludur.')).toBeVisible()

    await userEvent.type(screen.getByLabelText('Saat hakkı'), '0')
    await save()
    expect(
      await screen.findByText('Saat hakkı 1 veya daha büyük bir tam sayı olmalıdır.'),
    ).toBeVisible()
    expect(onSubmit).not.toHaveBeenCalled()

    await userEvent.clear(screen.getByLabelText('Saat hakkı'))
    await userEvent.type(screen.getByLabelText('Saat hakkı'), '8')
    await save()
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({ subscription_type: 'PAKET', package_hours: 8 }),
    )
  })

  it('checks the member and the period before sending', async () => {
    const onSubmit = vi.fn()
    render(<Harness onSubmit={onSubmit} />)

    await save()
    expect(await screen.findByText('Üye seçin.')).toBeVisible()
    expect(screen.getByText('Başlangıç tarihi zorunludur.')).toBeVisible()

    await fillDates('2027-02-03', '2027-01-04')
    await save()
    expect(await screen.findByText('Bitiş tarihi başlangıç tarihinden önce olamaz.')).toBeVisible()
    expect(screen.getByLabelText('Bitiş tarihi')).toHaveAttribute('aria-invalid', 'true')
    expect(onSubmit).not.toHaveBeenCalled()
  })

  it('guides the member search', async () => {
    const onMemberSearch = vi.fn()
    render(<Harness onMemberSearch={onMemberSearch} members={null} />)
    const select = screen.getByRole('combobox', { name: 'Üye' })
    expect(select).toHaveAccessibleDescription('Aramak için en az 2 harf yazın.')

    await userEvent.type(screen.getByRole('searchbox', { name: 'Üye ara' }), 'E')
    await new Promise((resolve) => setTimeout(resolve, 400))
    expect(onMemberSearch).not.toHaveBeenCalled()

    await userEvent.type(screen.getByRole('searchbox', { name: 'Üye ara' }), 'l')
    await vi.waitFor(() => expect(onMemberSearch).toHaveBeenCalledWith('El'))
    expect(select).toHaveAccessibleDescription('Üyeler aranıyor…')
  })

  it('shows the server field errors and other failures', async () => {
    const onSubmit = vi
      .fn()
      .mockRejectedValueOnce(
        new ApiError(400, {
          code: 'VALIDATION_ERROR',
          message: 'Girilen bilgileri kontrol edin.',
          details: { fields: { member_user_id: 'Pasif üye hesabına abonelik tanımlanamaz.' } },
        }),
      )
      .mockRejectedValueOnce(
        new ApiError(500, { code: 'INTERNAL_ERROR', message: 'Beklenmeyen bir hata oluştu.' }),
      )
    const onClose = vi.fn()
    render(<Harness onSubmit={onSubmit} onClose={onClose} />)
    await chooseMember()
    await fillDates('2027-01-04', '2027-02-03')

    await save()
    expect(await screen.findByText('Pasif üye hesabına abonelik tanımlanamaz.')).toBeVisible()

    await save()
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Abonelik oluşturulamadı.')
    expect(alert).toHaveTextContent('Beklenmeyen bir hata oluştu.')
    expect(onClose).not.toHaveBeenCalled()
  })

  it('previews a fixed-hour subscription but cannot save it yet', async () => {
    const onSubmit = vi.fn()
    render(<Harness onSubmit={onSubmit} />)

    await chooseMember()
    await userEvent.selectOptions(
      screen.getByRole('combobox', { name: 'Abonelik türü' }),
      'SABIT_SAAT',
    )
    await fillDates('2027-01-05', '2027-01-26')
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Alan' }), '3')
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Gün' }), '1')
    await userEvent.type(screen.getByLabelText('Başlangıç saati'), '21:00')

    expect(screen.getByText('Sabit saatli abonelik henüz kaydedilemiyor')).toBeVisible()
    const preview = within(screen.getByRole('region', { name: 'Sabit saat önizlemesi' }))
    expect(preview.getByText('Oluşacak randevular (Salı 21:00)')).toBeVisible()
    expect(preview.getAllByRole('listitem').map((item) => item.textContent)).toEqual([
      '05.01.2027',
      '12.01.2027',
      '19.01.2027',
      '26.01.2027',
    ])
    expect(preview.getByText('Çakışma kontrolü yapılmadı')).toBeVisible()

    const button = screen.getByRole('button', { name: 'Aboneliği Oluştur' })
    expect(button).toBeDisabled()
    await userEvent.type(screen.getByLabelText('Başlangıç saati'), '{Enter}')
    expect(onSubmit).not.toHaveBeenCalled()
  })
})
