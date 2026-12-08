import { useEffect, useRef } from 'react'
import { NavLink } from 'react-router'
import { usePermission } from '../shared/hooks/useAuth'
import { IconButton } from '../shared/ui/Button'
import { RunnerIcon } from '../shared/ui/icons'
import { MAIN_NAV, SETTINGS_NAV, type NavItem } from './navigation'
import styles from './AppLayout.module.css'
import { X } from 'lucide-react'

interface SidebarProps {
  /** Drawer state under 900 px (ignored on wider screens). */
  open: boolean
  /** Esc and the close button. */
  onDismiss: () => void
  /** A link was followed. */
  onNavigate: () => void
  id: string
}

function NavEntry({ item, onNavigate }: { item: NavItem; onNavigate: () => void }) {
  const Icon = item.icon
  return (
    <li>
      <NavLink
        to={item.path}
        end={item.path === '/'}
        className={styles.navItem}
        onClick={onNavigate}
      >
        <Icon />
        {item.label}
      </NavLink>
    </li>
  )
}

/** Navy sidebar; items the role cannot open are not shown (system-architecture §5). */
export function Sidebar({ open, onDismiss, onNavigate, id }: SidebarProps) {
  const { canOpenPage } = usePermission()
  const ref = useRef<HTMLElement>(null)

  // Drawer: move focus into it when it opens; Esc closes it.
  useEffect(() => {
    if (!open) return
    ref.current?.querySelector<HTMLElement>('a, button')?.focus()
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onDismiss()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [open, onDismiss])

  return (
    <aside
      ref={ref}
      id={id}
      className={open ? `${styles.sidebar} ${styles.sidebarOpen}` : styles.sidebar}
      aria-label="Ana menü"
    >
      <NavLink to="/" className={styles.brand} onClick={onNavigate} aria-label="STETS — Dashboard">
        <RunnerIcon strokeWidth={2} />
        STETS
      </NavLink>
      <IconButton label="Menüyü kapat" className={styles.drawerClose} onClick={onDismiss}>
        <X />
      </IconButton>
      <nav aria-label="Sayfalar" className={styles.nav}>
        <ul className={styles.navList}>
          {MAIN_NAV.filter((item) => canOpenPage(item.page)).map((item) => (
            <NavEntry key={item.path} item={item} onNavigate={onNavigate} />
          ))}
        </ul>
        <div className={styles.spacer} />
        <ul className={styles.navList}>
          <NavEntry item={SETTINGS_NAV} onNavigate={onNavigate} />
        </ul>
      </nav>
    </aside>
  )
}
