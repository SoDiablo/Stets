/**
 * The bell in the top bar (P3-K3). Owner: Kusai.
 * Unread counter, dropdown with the newest entries, "okundu" one by one or all at once; a click
 * opens the record. The list is refreshed every 60 seconds.
 */
import { useEffect, useRef, useState } from 'react'
import { BellIcon } from '../../shared/ui/icons'
import styles from './NotificationBell.module.css'
import { MarkAllReadButton, NotificationItems } from './NotificationItems'
import { useNotifications } from './use-notifications'

export function NotificationBell() {
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)

  const list = useNotifications()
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
            <MarkAllReadButton unread={unread} />
          </div>
          <NotificationItems list={list} onOpened={() => setOpen(false)} />
        </section>
      ) : null}
    </div>
  )
}
