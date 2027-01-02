/**
 * Isolated component tests: the components get their data through props (no API, no router
 * entry yet). They are not end-to-end browser tests.
 */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { mockApi } from '../../test/api-mock'
import { ToastProvider } from '../../shared/ui/Toast'
import { FixedSlotPreview } from './FixedSlotPreview'
import { SubscriptionDetail } from './SubscriptionDetail'
import { SubscriptionsView, type SubscriptionsViewProps } from './SubscriptionsView'
import { detail, listItem, movement, page, payment } from './test-data'
import { EMPTY_FILTERS } from './types'

// The rows carry the payment action (P3-L2), which uses react-query and toasts.
const show = (ui: ReactElement) =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ToastProvider>
        <MemoryRouter>{ui}</MemoryRouter>
      </ToastProvider>
    </QueryClientProvider>,
  )

function view(overrides: Partial<SubscriptionsViewProps> = {}) {
  const props: SubscriptionsViewProps = {
    list: { state: 'success', data: page([]) },
    filters: EMPTY_FILTERS,
    onFiltersChange: vi.fn(),
    onPageChange: vi.fn(),
    onCreate: vi.fn(),
    onOpen: vi.fn(),
    ...overrides,
  }
  show(<SubscriptionsView {...props} />)
  return props
}

describe('Abonelikler list', () => {
  it('shows one row per subscription with type, period, payment and status', async () => {
    const package_ = listItem({
      subscription_id: 2,
      subscription_type: 'PAKET',
      package_hours: 8,
      remaining_hours: 3,
      plan_name: 'Paket 8 Saat',
      payment_status: 'ODENDI',
      payment_state: 'ODENDI',
    })
    const fixed = listItem({
      subscription_id: 3,
      member_name: 'Can Demir',
      subscription_type: 'SABIT_SAAT',
      facility_id: 3,
      fixed_weekday: 1,
      fixed_start_time: '21:00:00',
      status: 'KAPANDI',
    })
    const props = view({ list: { state: 'success', data: page([listItem(), package_, fixed]) } })

    expect(screen.getByRole('heading', { level: 1, name: 'Abonelikler' })).toBeInTheDocument()
    const table = screen.getByRole('table', { name: 'Abonelik listesi' })
    const rows = within(table).getAllByRole('row').slice(1)
    expect(rows).toHaveLength(3)
    expect(rows[0]).toHaveTextContent('Sınırsız Aylık')
    expect(rows[0]).toHaveTextContent('04.01.2027 – 03.02.2027')
    expect(rows[0]).toHaveTextContent('elif@test.local')
    expect(rows[0]).toHaveTextContent('Ödeme bekleniyor')
    expect(rows[0]).toHaveTextContent('1.000,00 TL kaldı')
    expect(rows[0]).toHaveTextContent('Geçerli')
    expect(rows[1]).toHaveTextContent('3 / 8 saat kaldı')
    expect(rows[1]).toHaveTextContent('Ödendi')
    expect(rows[2]).toHaveTextContent('Her Salı 21:00')
    expect(rows[2]).toHaveTextContent('Kapandı')

    // the payment action only on rows still waiting for payment
    expect(within(rows[0]).getByRole('button', { name: 'Elif Şahin: Ödeme Kaydet' }))
    expect(within(rows[1]).queryByRole('button', { name: /Ödeme Kaydet/ })).toBeNull()

    await userEvent.click(screen.getByRole('button', { name: 'Can Demir: abonelik ayrıntısı' }))
    expect(props.onOpen).toHaveBeenCalledWith(fixed)
    await userEvent.click(screen.getByRole('button', { name: 'Yeni Abonelik' }))
    expect(props.onCreate).toHaveBeenCalledOnce()
  })

  it('shows loading, error and empty states instead of the table', async () => {
    const { unmount } = show(
      <SubscriptionsView
        list={{ state: 'pending' }}
        filters={EMPTY_FILTERS}
        onFiltersChange={vi.fn()}
        onPageChange={vi.fn()}
        onCreate={vi.fn()}
        onOpen={vi.fn()}
      />,
    )
    expect(screen.getByText('Abonelikler yükleniyor…')).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    unmount()

    const onRetry = vi.fn()
    const errorView = show(
      <SubscriptionsView
        list={{ state: 'error', message: 'Sunucu hatası.', onRetry }}
        filters={EMPTY_FILTERS}
        onFiltersChange={vi.fn()}
        onPageChange={vi.fn()}
        onCreate={vi.fn()}
        onOpen={vi.fn()}
      />,
    )
    expect(screen.getByRole('alert')).toHaveTextContent('Liste yüklenemedi')
    expect(screen.getByRole('alert')).toHaveTextContent('Sunucu hatası.')
    await userEvent.click(screen.getByRole('button', { name: 'Tekrar Dene' }))
    expect(onRetry).toHaveBeenCalledOnce()
    errorView.unmount()

    view()
    expect(screen.getByRole('heading', { name: 'Henüz abonelik yok' })).toBeInTheDocument()
  })

  it('reports filter changes and clears them when nothing matches', async () => {
    const onFiltersChange = vi.fn()
    view({
      list: { state: 'success', data: page([]) },
      filters: { q: 'zeynep', type: 'PAKET', status: '', payment: '' },
      onFiltersChange,
    })

    expect(screen.getByRole('heading', { name: 'Sonuç bulunamadı' })).toBeInTheDocument()
    expect(screen.getByText(/"zeynep" için eşleşen abonelik yok/)).toBeInTheDocument()

    await userEvent.selectOptions(
      screen.getByRole('combobox', { name: 'Abonelik durumu' }),
      'AKTIF',
    )
    expect(onFiltersChange).toHaveBeenLastCalledWith({
      q: 'zeynep',
      type: 'PAKET',
      status: 'AKTIF',
      payment: '',
    })
    await userEvent.selectOptions(screen.getByRole('combobox', { name: 'Abonelik türü' }), '')
    expect(onFiltersChange).toHaveBeenLastCalledWith({
      q: 'zeynep',
      type: '',
      status: '',
      payment: '',
    })
    // P3-L2: payment status filter
    await userEvent.selectOptions(
      screen.getByRole('combobox', { name: 'Ödeme durumu' }),
      'ODEME_BEKLENIYOR',
    )
    expect(onFiltersChange).toHaveBeenLastCalledWith({
      q: 'zeynep',
      type: 'PAKET',
      status: '',
      payment: 'ODEME_BEKLENIYOR',
    })

    await userEvent.click(screen.getByRole('button', { name: 'Filtreleri Temizle' }))
    expect(onFiltersChange).toHaveBeenLastCalledWith(EMPTY_FILTERS)
  })

  it('shows where the dates stand, and closed ones as closed', () => {
    view({
      list: {
        state: 'success',
        data: page([
          listItem({ subscription_id: 1, member_name: 'A', period: 'BASLAMADI' }),
          listItem({ subscription_id: 2, member_name: 'B', period: 'EK_SURE' }),
          listItem({ subscription_id: 3, member_name: 'C', period: 'BITTI' }),
          listItem({ subscription_id: 4, member_name: 'D', period: 'BITTI', status: 'KAPANDI' }),
        ]),
      },
    })

    const rows = within(screen.getByRole('table')).getAllByRole('row').slice(1)
    expect(
      rows.map(
        (row) => within(row).getAllByText(/Başlamadı|Ek süre|Süresi doldu|Kapandı/)[0].textContent,
      ),
    ).toEqual(['Başlamadı', 'Ek süre', 'Süresi doldu', 'Kapandı'])
  })

  it('pages through the list', async () => {
    const onPageChange = vi.fn()
    view({
      list: { state: 'success', data: page([listItem()], { total: 45, page: 1 }) },
      onPageChange,
    })

    expect(screen.getByText('45 abonelikten 1–20 gösteriliyor')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Sonraki sayfa' }))
    expect(onPageChange).toHaveBeenCalledWith(2)
  })
  it('searches members after typing stops', async () => {
    const onFiltersChange = vi.fn()
    view({ onFiltersChange })

    await userEvent.type(screen.getByRole('searchbox', { name: 'Üye ara' }), 'Elif')

    await vi.waitFor(() =>
      expect(onFiltersChange).toHaveBeenLastCalledWith({ ...EMPTY_FILTERS, q: 'Elif' }),
    )
  })
})

describe('Abonelik detail', () => {
  beforeEach(() => void mockApi({ 'GET /api/v1/subscription-history': page([]) }))

  it('shows the facts and the hour-credit ledger', () => {
    show(<SubscriptionDetail detail={{ state: 'success', data: detail() }} />)

    expect(screen.getByRole('heading', { name: 'Sınırsız Aylık' })).toBeInTheDocument()
    expect(screen.getByText('Elif Şahin (elif@test.local)')).toBeInTheDocument()
    expect(screen.getByText('7 / 8 saat')).toBeInTheDocument()
    expect(screen.getByText('08.02.2027 (5 gün)')).toBeInTheDocument()
    expect(screen.getByText('1 saat')).toBeInTheDocument() // make-up hours on the account
    const rows = within(screen.getByRole('table', { name: 'Saat hareketleri' }))
      .getAllByRole('row')
      .slice(1)
    expect(rows[0]).toHaveTextContent('Randevuda kullanıldı')
    expect(rows[0]).toHaveTextContent('−1')
    expect(rows[0]).toHaveTextContent('#41')
    expect(rows[0]).toHaveTextContent('Sistem')
    expect(rows[0]).toHaveTextContent('06.01.2027 18:00') // Istanbul time
    expect(rows[1]).toHaveTextContent('Paket saati tanımlandı')
    expect(rows[1]).toHaveTextContent('+8')
    expect(rows[1]).toHaveTextContent('Ayşe Yılmaz')
  })

  it('explains an empty ledger and labels refunds and make-up hours', () => {
    const { unmount } = show(
      <SubscriptionDetail
        detail={{
          state: 'success',
          data: detail({ subscription_type: 'SINIRSIZ', package_hours: null, movements: [] }),
        }}
      />,
    )
    expect(screen.getByRole('heading', { name: 'Saat hareketi yok' })).toBeInTheDocument()
    expect(screen.queryByText('Kalan saat hakkı')).not.toBeInTheDocument()
    unmount()

    show(
      <SubscriptionDetail
        detail={{
          state: 'success',
          data: detail({
            movements: [
              movement({ movement_id: 5, movement_type: 'IADE', hours: 1, note: 'Ücretsiz iptal' }),
              movement({ movement_id: 6, movement_type: 'TELAFI', pool: 'TELAFI', hours: 1 }),
            ],
          }),
        }}
      />,
    )
    expect(screen.getByText('İptalde iade edildi')).toBeInTheDocument()
    expect(screen.getByText('Ücretsiz iptal')).toBeInTheDocument()
    expect(screen.getByText('Telafi hakkı eklendi')).toBeInTheDocument()
  })

  it('shows the price, the payments with their correction, and the notes', () => {
    show(
      <SubscriptionDetail
        detail={{
          state: 'success',
          data: detail({
            discount_percent: '10.00',
            price: '900.00',
            paid_total: '400.00',
            remaining_amount: '500.00',
            payment_state: 'KISMI',
            payments: [
              payment({ payment_id: 2, amount: '-100.00', correction_of: 1, net_amount: null }),
              payment({ amount: '500.00', net_amount: '400.00' }),
            ],
            notes: [
              {
                note_id: 1,
                note: 'Cuma öder.',
                created_at: '2027-01-05T09:30:00Z',
                created_by_name: 'Zeynep Arslan',
              },
            ],
          }),
        }}
      />,
    )
    expect(screen.getByText('Kısmi ödendi')).toBeInTheDocument()
    expect(screen.getByText('1.000,00 TL yerine, %10 indirim')).toBeInTheDocument()
    const rows = within(screen.getByRole('list', { name: 'Ödemeler' })).getAllByRole('listitem')
    expect(rows[0]).toHaveTextContent('Düzeltme')
    expect(rows[0]).toHaveTextContent('−100,00 TL')
    expect(rows[1]).toHaveTextContent('Nakit')
    expect(screen.queryByRole('button', { name: /düzelt/ })).toBeNull() // no onCorrect: Teknik
    expect(screen.getByRole('list', { name: 'Notlar' })).toHaveTextContent(
      'Cuma öder.Zeynep Arslan · 05.01.2027 12:30',
    )
  })

  it('an old subscription without a price still shows who marked it as paid (P3-L2)', () => {
    show(
      <SubscriptionDetail
        detail={{
          state: 'success',
          data: detail({
            plan_id: null,
            plan_name: null,
            list_price: null,
            price: null,
            remaining_amount: null,
            payment_status: 'ODENDI',
            payment_state: 'ODENDI',
            paid_at: '2027-01-05T09:30:00Z',
            paid_marked_by_name: 'Zeynep Arslan',
          }),
        }}
      />,
    )
    expect(screen.getByText('Ödendi')).toBeInTheDocument()
    expect(screen.getByText('Ödemeyi kaydeden').nextSibling).toHaveTextContent(
      'Zeynep Arslan, 05.01.2027 12:30', // Istanbul time
    )
  })

  it('shows loading and error states', async () => {
    const { unmount } = show(<SubscriptionDetail detail={{ state: 'pending' }} />)
    expect(screen.getByText('Abonelik yükleniyor…')).toBeInTheDocument()
    unmount()

    const onRetry = vi.fn()
    show(<SubscriptionDetail detail={{ state: 'error', onRetry }} />)
    expect(screen.getByRole('alert')).toHaveTextContent('Abonelik yüklenemedi')
    await userEvent.click(screen.getByRole('button', { name: 'Tekrar Dene' }))
    expect(onRetry).toHaveBeenCalledOnce()
  })
})

describe('Fixed-hour conflict preview', () => {
  const dates = ['2027-01-05', '2027-01-12', '2027-01-19']

  it('marks conflicting dates with their reason', () => {
    show(
      <FixedSlotPreview
        dates={dates}
        weekday={1}
        startTime="21:00"
        conflicts={{ '2027-01-12': 'Saat dolu' }}
      />,
    )

    const preview = within(screen.getByRole('region', { name: 'Sabit saat önizlemesi' }))
    expect(preview.getByText('3 randevu · 1 çakışma')).toBeInTheDocument()
    expect(preview.getByRole('alert')).toHaveTextContent('1 tarihte çakışma var')
    const items = preview.getAllByRole('listitem')
    expect(items[0]).toHaveTextContent('05.01.2027Uygun')
    expect(items[1]).toHaveTextContent('12.01.2027ÇakışmaSaat dolu')
    expect(items[1]).toHaveAttribute('data-conflict', 'true')
  })

  it('does not claim the dates are free before the check has run', () => {
    show(<FixedSlotPreview dates={dates} weekday={1} startTime="21:00" conflicts={null} />)

    expect(screen.getByRole('status')).toHaveTextContent('Çakışma kontrolü yapılmadı')
    expect(screen.queryByText('Uygun')).not.toBeInTheDocument()
    expect(screen.getByText('3 randevu')).toBeInTheDocument()
  })

  it('says when the period has no such weekday', () => {
    show(<FixedSlotPreview dates={[]} weekday={1} startTime="21:00" conflicts={null} />)

    expect(screen.getByText('Seçilen dönemde bu güne denk gelen tarih yok.')).toBeInTheDocument()
  })
})
