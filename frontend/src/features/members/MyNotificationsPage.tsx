/** Bildirimlerim — /bildirimlerim (P3-K2). The same list as the bell, on a full page. */
import { Card } from '../../shared/ui/Card'
import { Page } from '../../shared/ui/Page'
import { MarkAllReadButton, NotificationItems } from '../notifications/NotificationItems'
import { useNotifications } from '../notifications/use-notifications'

export function MyNotificationsPage() {
  const list = useNotifications()
  const unread = list.data?.unread_count ?? 0
  return (
    <Page title="Bildirimlerim" breadcrumb={[{ label: 'Bildirimlerim' }]}>
      <Card
        title={unread > 0 ? `${unread} okunmamış bildirim` : 'Tüm bildirimler'}
        action={<MarkAllReadButton unread={unread} />}
      >
        <NotificationItems list={list} />
      </Card>
    </Page>
  )
}
