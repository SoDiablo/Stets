import { useState, type RefObject } from 'react'
import { useAuth, usePermission } from '../shared/hooks/useAuth'
import { roleLabel } from '../shared/labels/tr'
import { initials } from '../shared/format'
import { IconButton } from '../shared/ui/Button'
import { BellIcon, LogoutIcon, MenuIcon, SearchIcon } from '../shared/ui/icons'
import { useToast } from '../shared/ui/toast-context'
import styles from './AppLayout.module.css'

interface HeaderProps {
  drawerId: string
  drawerOpen: boolean
  onOpenDrawer: () => void
  menuButtonRef: RefObject<HTMLButtonElement | null>
}

export function Header({ drawerId, drawerOpen, onOpenDrawer, menuButtonRef }: HeaderProps) {
  const { user, logout } = useAuth()
  const { hasRole } = usePermission()
  const toast = useToast()
  const [loggingOut, setLoggingOut] = useState(false)

  if (!user) return null

  // RequireAuth sends the browser to /giris as soon as the session is gone.
  const handleLogout = async () => {
    setLoggingOut(true)
    await logout()
  }

  return (
    <header className={styles.header}>
      <IconButton
        ref={menuButtonRef}
        label="Menüyü aç"
        className={styles.menuBtn}
        aria-expanded={drawerOpen}
        aria-controls={drawerId}
        onClick={onOpenDrawer}
      >
        <MenuIcon />
      </IconButton>
      {/* Global search (desktop, staff). No search endpoint exists yet in the API contract. */}
      {hasRole('UYE') ? null : (
        <form
          className={styles.search}
          role="search"
          onSubmit={(event) => {
            event.preventDefault()
            toast.show('Genel arama henüz kullanılamıyor.')
          }}
        >
          <SearchIcon />
          <input type="search" name="q" placeholder="Arama yap" aria-label="Genel arama" />
        </form>
      )}
      <div className={styles.headerRight}>
        {/* Notification list arrives with the alerts endpoint (FR-13). */}
        <button
          type="button"
          className={styles.bell}
          aria-label="Bildirimler"
          onClick={() => toast.show('Bildirim listesi henüz kullanılamıyor.')}
        >
          <BellIcon />
        </button>
        <div className={styles.account}>
          <span className={styles.avatar} aria-hidden="true">
            {initials(user.full_name)}
          </span>
          <span className={styles.who}>
            <b>{user.full_name}</b>
            <small>{roleLabel[user.role.role_name]}</small>
          </span>
        </div>
        <IconButton
          label="Çıkış yap"
          onClick={handleLogout}
          disabled={loggingOut}
          aria-busy={loggingOut || undefined}
        >
          <LogoutIcon />
        </IconButton>
      </div>
    </header>
  )
}
