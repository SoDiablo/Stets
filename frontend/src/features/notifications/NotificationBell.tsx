/**
 * The bell in the top bar (P3-K3). Owner: Kusai.
 * Unread counter, dropdown with the newest entries, "okundu" one by one or all at once; a click
 * opens the record. The list is refreshed every 60 seconds.
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { formatDateTime } from '../../shared/format'
import { usePermission } from '../../shared/hooks/useAuth'
import { alertTypeLabel } from '../../shared/labels/tr'
import { Button } from '../../shared/ui/Button'
import { BellIcon } from '../../shared/ui/icons'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import { useToast } from '../../shared/ui/toast-context'
import { timeAgo } from '../dashboard/relative-time'
import { notificationKeys, notificationsApi, type NotificationItem } from './api'
import styles from './NotificationBell.module.css'
import { notificationTarget } from './target'

const REFRESH_MS = 60_000

function titleOf(item: NotificationItem): string {
  return item.title ?? (item.alert_type ? alertTypeLabel[item.alert_type] : 'Bildirim')
}

export function NotificationBell() {
  const { canOpenPage } = usePermission()
  const navigate = useNavigate()
  const toast = useToast()
  const queryClient = useQueryClient()
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)

  const list = useQuery({
    queryKey: notificationKeys.all,
    queryFn: ({ signal }) => notificationsApi.list(signal),
    refetchInterval: REFRESH_MS,
  })
  const onSettled = () => queryClient.invalidateQueries({ queryKey: notificationKeys.all })
  const onError = (error: Error) =>
    toast.show(error instanceof ApiError ? error.message : 'Bildirim güncellenemedi.', 'error')
  const markRead = useMutation({ mutationFn: notificationsApi.markRead, onSettled, onError })
  const markAll = useMutation({ mutationFn: notificationsApi.markAllRead, onSettled, onError })

  // Escape and a click elsewhere close the dropdown.
  useEffect(() => {
    if (!open) return
    const onPointerDown = (event: PointerEvent) => {
      if (!root.current?.contains(event.target as Node)) setOpen(false)
    }
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      setOpen(false)
      button.current?.focus()
    }
    document.addEventListener('pointerdown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('pointerdown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [open])

  const unread = list.data?.unread_count ?? 0

  const openRecord = async (item: NotificationItem, target: () => string | Promise<string>) => {
    if (!item.is_read) markRead.mutate(item)
    try {
      const path = await target()
      setOpen(false)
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

  let body
  if (list.data) {
    body =
      list.data.items.length === 0 ? (
        <EmptyState level={3} title="Bildirim yok">
          Sizi ilgilendiren yeni bir gelişme olduğunda burada görünür.
        </EmptyState>
      ) : (
        <ul className={styles.list}>{list.data.items.map(renderItem)}</ul>
      )
  } else if (list.isError) {
    body = <ErrorState title="Bildirimler yüklenemedi" onRetry={() => void list.refetch()} />
  } else {
    body = <Skeleton lines={3} label="Bildirimler yükleniyor" />
  }

  return (
    <div ref={root} className={styles.root}>
      <button
        ref={button}
        type="button"
        className={styles.bell}
        aria-label={unread > 0 ? `Bildirimler (${unread} okunmamış)` : 'Bildirimler'}
        aria-expanded={open}
        onClick={() => {
          if (!open) void list.refetch()
          setOpen(!open)
        }}
      >
        <BellIcon />
        {unread > 0 ? (
          <span className={styles.count} aria-hidden="true">
            {unread > 99 ? '99+' : unread}
          </span>
        ) : null}
      </button>
      {open ? (
        <section className={styles.panel} aria-label="Bildirim listesi">
          <div className={styles.head}>
            <h2>Bildirimler</h2>
            <Button
              variant="ghost"
              disabled={unread === 0 || markAll.isPending}
              onClick={() => markAll.mutate()}
            >
              Tümünü okundu yap
            </Button>
          </div>
          {body}
        </section>
      ) : null}
    </div>
  )
}
