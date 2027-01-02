/** The page a notification opens. Pages the role may not open get no link. */
import { api } from '../../shared/api/client'
import type { PageKey } from '../../shared/permissions'
import type { Assignment } from '../assignments/api'
import type { NotificationItem } from './api'

interface Target {
  page: PageKey
  path: (id: number) => string | Promise<string>
}

/** Several targets: the first page the role may open (member page or staff page). */
const TARGETS: Record<string, Target | Target[]> = {
  equipment: { page: 'stok', path: (id) => `/stok/urunler/${id}` },
  // An assignment has no page of its own: it is shown on the person's page.
  assignment: {
    page: 'zimmet',
    path: async (id) => {
      const assignment = await api.get<Assignment>(`/assignments/${id}`)
      return `/zimmet/kisiler/${assignment.person.person_id}`
    },
  },
  maintenance_plan: { page: 'bakim', path: () => '/bakim' },
  fault_report: { page: 'arizalar', path: (id) => `/arizalar?ariza=${id}` },
  reservation: [
    { page: 'randevularim', path: () => '/randevularim' },
    { page: 'randevular', path: () => '/randevular' },
    // Depo Sorumlusu: a new equipment request (P3-H3)
    { page: 'ekipmanTalepleri', path: () => '/ekipman-talepleri' },
  ],
  access_log: { page: 'randevularim', path: () => '/randevularim' },
  erasure_request: { page: 'kvkkTalepleri', path: () => '/kvkk-talepleri' },
  subscription: [
    { page: 'aboneligim', path: () => '/aboneligim' },
    { page: 'abonelikler', path: () => '/abonelikler' },
  ],
}

export function notificationTarget(
  item: NotificationItem,
  canOpenPage: (page: PageKey) => boolean,
): (() => string | Promise<string>) | null {
  const targets = item.entity_type ? TARGETS[item.entity_type] : undefined
  const target = [targets ?? []].flat().find(({ page }) => canOpenPage(page))
  const id = item.entity_id
  if (!target || id === null) return null
  return () => target.path(id)
}
