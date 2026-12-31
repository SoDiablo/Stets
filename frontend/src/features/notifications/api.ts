/** Notification center (P3-K3): the user's own notifications and the open alerts of their role. */
import { api } from '../../shared/api/client'
import type { AlertType } from '../../shared/labels/tr'

export interface NotificationItem {
  source: 'notification' | 'alert'
  id: number
  /** Only for alerts; the label is the title. */
  alert_type: AlertType | null
  title: string | null
  message: string
  entity_type: string | null
  entity_id: number | null
  is_read: boolean
  created_at: string
}

export interface NotificationList {
  items: NotificationItem[]
  /** Also counts unread entries that are too old for `items`. */
  unread_count: number
}

export const notificationKeys = { all: ['notifications'] as const }

export const notificationsApi = {
  list: (signal?: AbortSignal) =>
    api.get<NotificationList>('/notifications', undefined, { signal }),
  markRead: ({ source, id }: NotificationItem) =>
    api.patch<void>(`/${source === 'alert' ? 'alerts' : 'notifications'}/${id}/read`),
  markAllRead: () => api.patch<void>('/notifications/read-all'),
}
