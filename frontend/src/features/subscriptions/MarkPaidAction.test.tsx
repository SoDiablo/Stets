/**
 * P3-L2 (#126): "Ödendi Olarak İşaretle" and the payment badge. Isolated component tests; the
 * network is answered by mockApi at the real /subscriptions/{id}/mark-paid path.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import type { PaymentState } from '../../shared/labels/tr'
import { ToastProvider } from '../../shared/ui/Toast'
import { apiError, jsonResponse, mockApi } from '../../test/api-mock'
import { MarkPaidAction, type MarkPaidActionProps } from './MarkPaidAction'
import { PaymentStateBadge } from './PaymentStateBadge'

const URL = 'POST /api/v1/subscriptions/:id/mark-paid'
const PAID = {
  subscription_id: 5,
  payment_status: 'ODENDI',
  paid_at: '2027-01-02T09:00:00Z',
  paid_marked_by: 1,
}

function setup(props: Partial<MarkPaidActionProps> = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const invalidate = vi.spyOn(queryClient, 'invalidateQueries')
  const onPaid = vi.fn()
  render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <MarkPaidAction
          subscriptionId={5}
          paymentStatus="ODEME_BEKLENIYOR"
          memberName="Elif Şahin"
          summary="Paket, 02.01.2027 – 01.02.2027"
          onPaid={onPaid}
          {...props}
        />
      </ToastProvider>
    </QueryClientProvider>,
  )
  return { invalidate, onPaid, user: userEvent.setup() }
}

// One per row in the list, so the member's name is part of its name.
const openButton = () => screen.getByRole('button', { name: 'Elif Şahin: Ödendi Olarak İşaretle' })
const dialog = () => screen.getByRole('dialog', { name: 'Ödeme alındı olarak kaydedilsin mi?' })
const confirmButton = () => within(dialog()).getByRole('button', { name: /Ödendi Olarak İşaretle/ })

describe('MarkPaidAction (P3-L2)', () => {
  it('offers the action only while the payment is pending', () => {
    setup({ paymentStatus: 'ODENDI' })
    expect(screen.queryByRole('button', { name: /Ödendi Olarak İşaretle/ })).toBeNull()
  })

  it('asks first and sends nothing when cancelled', async () => {
    const api = mockApi({ [URL]: PAID })
    const { user } = setup()

    await user.click(openButton())
    expect(dialog()).toHaveTextContent('Elif Şahin: Paket, 02.01.2027 – 01.02.2027.')
    expect(dialog()).toHaveTextContent('geri alınamaz')
    await user.click(within(dialog()).getByRole('button', { name: 'Vazgeç' }))

    expect(screen.queryByRole('dialog')).toBeNull()
    expect(api.calls.filter((call) => call.method === 'POST')).toEqual([])
  })

  it('marks the subscription paid, says so and refreshes subscriptions and dashboard', async () => {
    const api = mockApi({ [URL]: PAID })
    const { user, invalidate, onPaid } = setup()

    await user.click(openButton())
    await user.click(confirmButton())

    expect(await screen.findByText('Ödeme kaydedildi: Elif Şahin.')).toBeInTheDocument()
    expect(api.calls.map((call) => `${call.method} ${call.path}`)).toContain(
      'POST /api/v1/subscriptions/5/mark-paid',
    )
    expect(onPaid).toHaveBeenCalledWith(PAID)
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['subscriptions'] })
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['dashboard', 'summary'] })
  })

  it('shows the request as busy until the server answers', async () => {
    let answer: (response: Response) => void = () => {}
    mockApi({ [URL]: () => new Promise<Response>((resolve) => (answer = resolve)) })
    const { user } = setup()

    await user.click(openButton())
    await user.click(confirmButton())

    await waitFor(() => expect(confirmButton()).toBeDisabled())
    expect(confirmButton()).toHaveAttribute('aria-busy', 'true')
    answer(jsonResponse(PAID))
    expect(await screen.findByText('Ödeme kaydedildi: Elif Şahin.')).toBeInTheDocument()
  })

  it('shows the server message when it was already paid, and still refreshes', async () => {
    const message = 'Bu aboneliğin ödemesi zaten alınmış.'
    mockApi({ [URL]: apiError(409, 'CONFLICT', message) })
    const { user, invalidate, onPaid } = setup()

    await user.click(openButton())
    await user.click(confirmButton())

    expect(await screen.findByText(message)).toBeInTheDocument()
    expect(onPaid).not.toHaveBeenCalled()
    await waitFor(() => expect(invalidate).toHaveBeenCalledWith({ queryKey: ['subscriptions'] }))
  })

  it('shows the 403 message to a role without the right', async () => {
    const message = 'Bu işlem için yetkiniz yok.'
    mockApi({ [URL]: apiError(403, 'FORBIDDEN', message) })
    const { user } = setup()

    await user.click(openButton())
    await user.click(confirmButton())

    expect(await screen.findByText(message)).toBeInTheDocument()
  })
})

describe('PaymentStateBadge (#175)', () => {
  it.each<[PaymentState, string]>([
    ['ODENDI', 'Ödendi'],
    ['KISMI', 'Kısmi ödendi'],
    ['ODEME_BEKLENIYOR', 'Ödeme bekleniyor'],
    ['GECIKTI', 'Gecikti'],
  ])('labels %s in Turkish', (state, text) => {
    render(<PaymentStateBadge state={state} />)
    expect(screen.getByText(text)).toBeInTheDocument()
  })
})
