/** Booking screen of the member (P3-H1, #121). Owner: Hussam replaces the placeholder. */
import type { RouteObject } from 'react-router'
import { PlaceholderPage } from '../../shared/ui/PlaceholderPage'

/** Mounted at /randevularim/yeni; "Randevu Al" on "Randevularım" leads here. */
export const newReservationRoute: RouteObject = {
  path: 'yeni',
  element: (
    <PlaceholderPage
      title="Randevu Al"
      breadcrumb={[{ label: 'Randevularım', to: '/randevularim' }, { label: 'Randevu Al' }]}
    />
  ),
}
