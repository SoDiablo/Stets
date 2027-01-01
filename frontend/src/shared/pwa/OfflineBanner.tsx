/** Says that the connection is gone; loads the page again when it is back. No offline data. */
import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import styles from './Pwa.module.css'

/** An open form or a running camera (Kapı Okuyucu) must survive a short break. */
const KEEP_PAGE = 'dialog[open], video, input:focus, textarea:focus, select:focus'

export function OfflineBanner({ reload = () => window.location.reload() }) {
  const queryClient = useQueryClient()
  const [offline, setOffline] = useState(() => !navigator.onLine)

  useEffect(() => {
    const onOffline = () => setOffline(true)
    const onOnline = () => {
      setOffline(false)
      if (document.querySelector(KEEP_PAGE)) void queryClient.invalidateQueries()
      else reload()
    }
    window.addEventListener('offline', onOffline)
    window.addEventListener('online', onOnline)
    return () => {
      window.removeEventListener('offline', onOffline)
      window.removeEventListener('online', onOnline)
    }
  }, [queryClient, reload])

  return (
    <div role="status">
      {offline ? (
        <p className={styles.offline}>
          İnternet bağlantısı yok. Bağlantı gelince sayfa yenilenecek.
        </p>
      ) : null}
    </div>
  )
}
