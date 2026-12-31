/** The page a notification opens. Pages the role may not open get no link. */
import { api } from '../../shared/api/client'
import type { PageKey } from '../../shared/permissions'
import type { Assignment } from '../assignments/api'
import type { NotificationItem } from './api'

interface Target {
  page: PageKey
  path: (id: number) => string | Promise<string>
}

const TARGETS: Record<string, Target> = {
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
  reservation: { page: 'randevularim', path: () => '/randevularim' },
  subscription: { page: 'aboneligim', path: () => '/aboneligim' },
}

export function notificationTarget(
  item: NotificationItem,
  canOpenPage: (page: PageKey) => boolean,
): (() => string | Promise<string>) | null {
  const target = item.entity_type ? TARGETS[item.entity_type] : undefined
  const id = item.entity_id
  if (!target || id === null || !canOpenPage(target.page)) return null
  return () => target.path(id)
}
