/**
 * P3-L3 (#127): the member's "Aboneliği Yenile". Isolated component tests; the network is
 * answered by mockApi at the real /subscriptions/{id}/renewal path.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { ToastProvider } from '../../shared/ui/Toast'
import { apiError, jsonResponse, mockApi } from '../../test/api-mock'
import { RenewalRequestAction, type RenewalRequestActionProps } from './RenewalRequestAction'

const URL = 'POST /api/v1/subscriptions/:id/renewal'
const RENEWED = {
  subscription_id: 31,
  renews_subscription_id: 7,
  subscription_type: 'PAKET',
  starts_on: '2027-02-01',
  ends_on: '2027-03-02',
  package_hours: 8,
  payment_status: 'ODEME_BEKLENIYOR',
}

function setup(props: Partial<RenewalRequestActionProps> = {}) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const invalidate = vi.spyOn(queryClient, 'invalidateQueries')
  const onRequested = vi.fn()
  render(
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <RenewalRequestAction
          subscriptionId={7}
          name="Paket abonelik"
          nextPeriod={{ starts_on: '2027-02-01', ends_on: '2027-03-02' }}
          requested={false}
          onRequested={onRequested}
          {...props}
        />
      </ToastProvider>
    </QueryClientProvider>,
  )
  return { invalidate, onRequested, user: userEvent.setup() }
}

const openButton = () => screen.getByRole('button', { name: 'Aboneliği Yenile' })
const dialog = () => screen.getByRole('dialog', { name: 'Aboneliğiniz yenilensin mi?' })
const confirmButton = () => within(dialog()).getByRole('button', { name: /Aboneliği Yenile/ })

describe('RenewalRequestAction (P3-L3)', () => {
  it('is not offered again once a request exists', () => {
    setup({ requested: true })
    expect(screen.queryByRole('button', { name: 'Aboneliği Yenile' })).toBeNull()
  })

  it('asks first, explains the payment, and sends nothing when cancelled', async () => {
    const api = mockApi({ [URL]: RENEWED })
    const { user } = setup()

    await user.click(openButton())
    expect(dialog()).toHaveTextContent('Yeni dönem: 01.02.2027 – 02.03.2027 (Paket abonelik).')
    expect(dialog()).toHaveTextContent('"Ödeme bekleniyor"')
    await user.click(within(dialog()).getByRole('button', { name: 'Vazgeç' }))

    expect(screen.queryByRole('dialog')).toBeNull()
    expect(api.calls.filter((call) => call.method === 'POST')).toEqual([])
  })

  it('sends the request, shows the new period and refreshes the member panel', async () => {
    const api = mockApi({ [URL]: RENEWED })
    const { user, invalidate, onRequested } = setup()

    await user.click(openButton())
    await user.click(confirmButton())

    expect(
      await screen.findByText('Yenileme talebiniz alındı. Yeni dönem: 01.02.2027 – 02.03.2027.'),
    ).toBeInTheDocument()
    expect(api.calls.map((call) => `${call.method} ${call.path}`)).toContain(
      'POST /api/v1/subscriptions/7/renewal',
    )
    expect(onRequested).toHaveBeenCalledWith(RENEWED)
    await waitFor(() => expect(invalidate).toHaveBeenCalledWith({ queryKey: ['me'] }))
  })

  it('shows the request as busy until the server answers', async () => {
    let answer: (response: Response) => void = () => {}
    mockApi({ [URL]: () => new Promise<Response>((resolve) => (answer = resolve)) })
    const { user } = setup()

    await user.click(openButton())
    await user.click(confirmButton())

    await waitFor(() => expect(confirmButton()).toBeDisabled())
    answer(jsonResponse(RENEWED))
    expect(await screen.findByText(/Yenileme talebiniz alındı/)).toBeInTheDocument()
  })

  it.each([
    'Bu abonelik için yenileme talebiniz zaten alındı.',
    'Sabit saat aboneliği şimdilik yalnızca danışmada yenilenebilir. Lütfen personele başvurun.',
  ])('shows the server refusal "%s"', async (message) => {
    mockApi({ [URL]: apiError(409, 'CONFLICT', message) })
    const { user, onRequested } = setup()

    await user.click(openButton())
    await user.click(confirmButton())

    expect(await screen.findByText(message)).toBeInTheDocument()
    expect(onRequested).not.toHaveBeenCalled()
  })
})
