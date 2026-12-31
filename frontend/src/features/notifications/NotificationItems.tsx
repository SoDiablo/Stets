/** The notification rows and their "okundu" actions: used by the bell and "Bildirimlerim". */
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { formatDateTime } from '../../shared/format'
import { usePermission } from '../../shared/hooks/useAuth'
import { alertTypeLabel } from '../../shared/labels/tr'
import { Button } from '../../shared/ui/Button'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import { useToast } from '../../shared/ui/toast-context'
import { timeAgo } from '../dashboard/relative-time'
import { notificationKeys, notificationsApi, type NotificationItem } from './api'
import styles from './NotificationBell.module.css'
import { notificationTarget } from './target'
import type { useNotifications } from './use-notifications'

function titleOf(item: NotificationItem): string {
  return item.title ?? (item.alert_type ? alertTypeLabel[item.alert_type] : 'Bildirim')
}

function useReadMutation<T>(mutationFn: (value: T) => Promise<void>) {
  const toast = useToast()
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSettled: () => queryClient.invalidateQueries({ queryKey: notificationKeys.all }),
    onError: (error: Error) =>
      toast.show(error instanceof ApiError ? error.message : 'Bildirim güncellenemedi.', 'error'),
  })
}

export function MarkAllReadButton({ unread }: { unread: number }) {
  const markAll = useReadMutation<void>(notificationsApi.markAllRead)
  return (
    <Button
      variant="ghost"
      disabled={unread === 0 || markAll.isPending}
      onClick={() => markAll.mutate()}
    >
      Tümünü okundu yap
    </Button>
  )
}

export interface NotificationItemsProps {
  list: ReturnType<typeof useNotifications>
  /** After a click opened the record (the bell closes its dropdown). */
  onOpened?: () => void
}

export function NotificationItems({ list, onOpened }: NotificationItemsProps) {
  const { canOpenPage } = usePermission()
  const navigate = useNavigate()
  const toast = useToast()
  const markRead = useReadMutation(notificationsApi.markRead)

  const openRecord = async (item: NotificationItem, target: () => string | Promise<string>) => {
    if (!item.is_read) markRead.mutate(item)
    try {
      const path = await target()
      onOpened?.()
      void navigate(path)
    } catch (error) {
      toast.show(error instanceof ApiError ? error.message : 'Kayıt açılamadı.', 'error')
    }
  }

  const renderItem = (item: NotificationItem) => {
    const target = notificationTarget(item, canOpenPage)
    const text = (
      <>
        <b>{titleOf(item)}</b>
        <span>{item.message}</span>
        <time dateTime={item.created_at} title={formatDateTime(item.created_at)}>
          {timeAgo(item.created_at)}
        </time>
      </>
    )
    return (
      <li
        key={`${item.source}-${item.id}`}
        className={item.is_read ? styles.item : `${styles.item} ${styles.unread}`}
      >
        {target ? (
          <button
            type="button"
            className={styles.text}
            onClick={() => void openRecord(item, target)}
          >
            {text}
          </button>
        ) : (
          <div className={styles.text}>{text}</div>
        )}
        {item.is_read ? null : (
          <Button
            variant="ghost"
            aria-label={`${titleOf(item)}: okundu yap`}
            disabled={markRead.isPending}
            onClick={() => markRead.mutate(item)}
          >
            Okundu yap
          </Button>
        )}
      </li>
    )
  }

  if (list.data) {
    return list.data.items.length === 0 ? (
      <EmptyState level={3} title="Bildirim yok">
        Sizi ilgilendiren yeni bir gelişme olduğunda burada görünür.
      </EmptyState>
    ) : (
      <ul className={styles.list}>{list.data.items.map(renderItem)}</ul>
    )
  }
  if (list.isError) {
    return <ErrorState title="Bildirimler yüklenemedi" onRetry={() => void list.refetch()} />
  }
  return <Skeleton lines={3} label="Bildirimler yükleniyor" />
}
