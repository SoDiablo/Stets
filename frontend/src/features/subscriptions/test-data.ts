/** Test data for the subscription components (tests only). Shapes of the real staff API. */
import type { Page } from '../../shared/api/client'
import type { AuthState } from '../../shared/hooks/useAuth'
import type { RoleName } from '../../shared/labels/tr'
import type { Plan } from './plan-api'
import type {
  CreditMovementRow,
  PaymentRow,
  SubscriptionDetailData,
  SubscriptionListItem,
} from './types'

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
    plan_id: 1,
    plan_name: 'Sınırsız Aylık',
    list_price: '1000.00',
    discount_percent: null,
    custom_price: null,
    price: '1000.00',
    paid_total: '0.00',
    remaining_amount: '1000.00',
    payment_state: 'ODEME_BEKLENIYOR',
    ...overrides,
  }
}

export function plan(overrides: Partial<Plan> = {}): Plan {
  return {
    plan_id: 1,
    name: 'Sınırsız Aylık',
    subscription_type: 'SINIRSIZ',
    duration_kind: 'AYLIK',
    package_hours: null,
    price: '1000.00',
    description: null,
    is_active: true,
    sort_order: 1,
    availability_kind: 'SURESIZ',
    available_from: null,
    available_until: null,
    is_offered: true,
    ...overrides,
  }
}

export function page<T>(items: T[], overrides: Partial<Page<T>> = {}): Page<T> {
  return { items, total: items.length, page: 1, page_size: 20, ...overrides }
}

export function payment(overrides: Partial<PaymentRow> = {}): PaymentRow {
  return {
    payment_id: 1,
    amount: '500.00',
    method: 'NAKIT',
    note: null,
    paid_at: '2027-01-05T09:30:00Z',
    created_at: '2027-01-05T09:30:00Z',
    recorded_by_name: 'Ayşe Yılmaz',
    correction_of: null,
    net_amount: '500.00',
    ...overrides,
  }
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
    payments: [],
    notes: [],
    renewal_discount_percent: null,
    renewal_price: null,
    renewal_requested: false,
    renews_subscription_id: null,
    next_period: {
      starts_on: '2027-02-04',
      ends_on: '2027-03-05',
      list_price: '1000.00',
      price: '1000.00',
    },
    member_last_method: null,
    ...overrides,
  }
}

/** Value of AuthContext for a page rendered without the whole app. */
export function signedInAs(role_name: RoleName): AuthState {
  return {
    status: 'authenticated',
    user: {
      user_id: 1,
      full_name: 'Ayşe Yılmaz',
      email: 'ayse@test.local',
      role: { role_id: 1, role_name },
    },
    sessionExpired: false,
    loggedOut: false,
    login: () => Promise.reject(new Error('not used')),
    noticeConfirmed: () => undefined,
    logout: () => Promise.resolve(),
  }
}
