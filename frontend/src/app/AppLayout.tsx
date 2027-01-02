import { Suspense, useCallback, useEffect, useRef, useState } from 'react'
import { Outlet, ScrollRestoration, useLocation } from 'react-router'
import { PrivacyLinks } from '../features/privacy/PrivacyLinks'
import { Skeleton } from '../shared/ui/States'
import { Header } from './Header'
import { Sidebar } from './Sidebar'
import styles from './AppLayout.module.css'

const DRAWER_ID = 'ana-menu'
const DRAWER_QUERY = '(max-width: 900px)'

/** Sidebar + header + content for every authenticated page (design reference §3). */
export function AppLayout() {
  const location = useLocation()
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [drawerPath, setDrawerPath] = useState(location.pathname)
  const menuButton = useRef<HTMLButtonElement>(null)

  // Navigating closes the drawer (derived during render, no effect needed).
  if (drawerPath !== location.pathname) {
    setDrawerPath(location.pathname)
    if (drawerOpen) setDrawerOpen(false)
  }

  // Growing the window past 900 px turns the drawer back into the fixed sidebar.
  useEffect(() => {
    const query = window.matchMedia(DRAWER_QUERY)
    const onChange = () => {
      if (!query.matches) setDrawerOpen(false)
    }
    query.addEventListener('change', onChange)
    return () => query.removeEventListener('change', onChange)
  }, [])

  // Esc, the close button or the backdrop return focus to the menu button — after React has
  // removed `inert` from the header (focusing an inert element does nothing).
  const returnFocus = useRef(false)
  useEffect(() => {
    if (!drawerOpen && returnFocus.current) {
      returnFocus.current = false
      menuButton.current?.focus()
    }
  }, [drawerOpen])

  const dismissDrawer = useCallback(() => {
    returnFocus.current = true
    setDrawerOpen(false)
  }, [])

  const closeAfterNavigation = useCallback(() => setDrawerOpen(false), [])

  return (
    <div className={styles.app}>
      <a className={styles.skip} href="#icerik" inert={drawerOpen || undefined}>
        Ana içeriğe geç
      </a>
      <Sidebar
        id={DRAWER_ID}
        open={drawerOpen}
        onDismiss={dismissDrawer}
        onNavigate={closeAfterNavigation}
      />
      {drawerOpen ? (
        <button
          type="button"
          className={styles.backdrop}
          aria-label="Menüyü kapat"
          tabIndex={-1}
          onClick={dismissDrawer}
        />
      ) : null}
      <div className={styles.main} inert={drawerOpen || undefined}>
        <Header
          drawerId={DRAWER_ID}
          drawerOpen={drawerOpen}
          onOpenDrawer={() => setDrawerOpen(true)}
          menuButtonRef={menuButton}
        />
        <main id="icerik" className={styles.content} tabIndex={-1}>
          <Suspense fallback={<Skeleton lines={5} />}>
            <Outlet />
          </Suspense>
        </main>
        {/* A new page starts at the top (#192); "Geri" returns to the old position. */}
        <ScrollRestoration />
        <footer className={styles.footer}>
          <PrivacyLinks />
        </footer>
      </div>
    </div>
  )
}
