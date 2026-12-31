import { useQuery } from '@tanstack/react-query'
import { notificationKeys, notificationsApi } from './api'

const REFRESH_MS = 60_000

/** One shared list for the bell and "Bildirimlerim", refreshed every 60 seconds. */
export function useNotifications() {
  return useQuery({
    queryKey: notificationKeys.all,
    queryFn: ({ signal }) => notificationsApi.list(signal),
    refetchInterval: REFRESH_MS,
  })
}
