/** Test data for the subscription components (tests only). Shapes of the real staff API. */
import type { Page } from '../../shared/api/client'
import type { CreditMovementRow, SubscriptionDetailData, SubscriptionListItem } from './types'

export function listItem(overrides: Partial<SubscriptionListItem> = {}): SubscriptionListItem {
  return {
    subscription_id: 1,
    member_user_id: 9,
    member_name: 'Elif Şahin',
    member_email: 'elif@test.local',
    subscription_type: 'SINIRSIZ',
    facility_id: null,
    starts_on: '2027-01-04',
    ends_on: '2027-02-03',
    grace_days: 5,
    grace_ends_on: '2027-02-08',
    period: 'GECERLI',
    package_hours: null,
    remaining_hours: null,
    fixed_weekday: null,
    fixed_start_time: null,
    payment_status: 'ODEME_BEKLENIYOR',
    paid_at: null,
    status: 'AKTIF',
    created_at: '2027-01-04T07:30:00Z',
    created_by_name: 'Ayşe Yılmaz',
    ...overrides,
  }
}

export function page<T>(items: T[], overrides: Partial<Page<T>> = {}): Page<T> {
  return { items, total: items.length, page: 1, page_size: 20, ...overrides }
}

export function movement(overrides: Partial<CreditMovementRow> = {}): CreditMovementRow {
  return {
    movement_id: 1,
    movement_type: 'PAKET',
    pool: 'PAKET',
    hours: 8,
    reservation_id: null,
    note: null,
    created_at: '2027-01-04T07:30:00Z',
    created_by_name: 'Ayşe Yılmaz',
    ...overrides,
  }
}

export function detail(overrides: Partial<SubscriptionDetailData> = {}): SubscriptionDetailData {
  return {
    ...listItem({
      subscription_type: 'PAKET',
      package_hours: 8,
      remaining_hours: 7,
    }),
    member_makeup_hours: 1,
    paid_marked_by_name: null,
    movements: [
      movement({
        movement_id: 2,
        movement_type: 'KULLANIM',
        hours: -1,
        reservation_id: 41,
        created_at: '2027-01-06T15:00:00Z',
        created_by_name: null,
      }),
      movement(),
    ],
    ...overrides,
  }
}
