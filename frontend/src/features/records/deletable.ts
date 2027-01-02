/** GET /records/{kind}/deletable (#178): which records of a list were never used. */
import { useQuery } from '@tanstack/react-query'
import { api } from '../../shared/api/client'
import { usePermission } from '../../shared/hooks/useAuth'

export type RecordKind =
  | 'plans'
  | 'users'
  | 'facilities'
  | 'categories'
  | 'equipment'
  | 'gates'
  | 'closures'
  | 'maintenance-plans'

export const deletableKey = ['deletable'] as const

const NONE: ReadonlySet<number> = new Set()

/** The records of a page that were never used; empty for every role but the Yönetici. */
export function useDeletable(kind: RecordKind, ids: readonly number[] = []): ReadonlySet<number> {
  const isManager = usePermission().hasRole('YONETICI')
  const query = ids.map((id) => `ids=${id}`).join('&')
  const found = useQuery({
    queryKey: [...deletableKey, kind, query],
    queryFn: ({ signal }) =>
      api.get<number[]>(`/records/${kind}/deletable?${query}`, undefined, { signal }),
    select: (list): ReadonlySet<number> => new Set(list),
    enabled: isManager && ids.length > 0,
  })
  return found.data ?? NONE
}
