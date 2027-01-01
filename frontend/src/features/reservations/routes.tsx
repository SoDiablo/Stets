/** Booking screen of the member and the staff reservation pages (P3-H1, #121). Owner: Hussam. */
import type { RouteObject } from 'react-router'
import { lazyPage } from '../../shared/routing'

const bookingRoute = (forMember: boolean): RouteObject => ({
  path: 'yeni',
  ...lazyPage(() =>
    import('./BookingPage').then(
      ({ BookingPage }) =>
        function Booking() {
          return <BookingPage forMember={forMember} />
        },
    ),
  ),
})

/** Mounted at /randevularim/yeni; "Randevu Al" on "Randevularım" leads here. */
export const newReservationRoute = bookingRoute(false)

/** /randevular: Yönetici and Teknik Personel. */
export const reservationsRoutes: RouteObject[] = [
  {
    index: true,
    ...lazyPage(() => import('./ReservationsPage').then((m) => m.ReservationsPage)),
  },
  bookingRoute(true),
]

/** /ekipman-talepleri: Depo Sorumlusu and Yönetici (P3-H3). */
export const equipmentRequestsRoutes: RouteObject[] = [
  {
    index: true,
    ...lazyPage(() => import('./EquipmentRequestsPage').then((m) => m.EquipmentRequestsPage)),
  },
]
