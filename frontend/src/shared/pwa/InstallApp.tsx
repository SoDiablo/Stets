/** "Uygulamayı yükle": on the login page until it is closed, and always in Ayarlar. */
import { useState } from 'react'
import { Button } from '../ui/Button'
import { installApp, useInstallOption } from './install'
import styles from './Pwa.module.css'

const DISMISSED_KEY = 'stets.v1.installDismissed'

function readDismissed(): boolean {
  try {
    return window.localStorage.getItem(DISMISSED_KEY) === '1'
  } catch {
    return false
  }
}

export function InstallApp({ dismissible = false }: { dismissible?: boolean }) {
  const option = useInstallOption()
  const [dismissed, setDismissed] = useState(() => dismissible && readDismissed())
  if (option === null || dismissed) return null

  const dismiss = () => {
    setDismissed(true)
    try {
      window.localStorage.setItem(DISMISSED_KEY, '1')
    } catch {
      // Storage is blocked: it is shown again next time.
    }
  }

  return (
    <div className={styles.install}>
      <p>
        {option === 'ios'
          ? 'Uygulamayı yüklemek için: Paylaş → Ana Ekrana Ekle.'
          : 'STETS’i ana ekranınızdan, ayrı bir uygulama gibi açın.'}
      </p>
      <div className={styles.actions}>
        {option === 'prompt' ? (
          <Button variant="secondary" onClick={() => void installApp()}>
            Uygulamayı yükle
          </Button>
        ) : null}
        {dismissible ? (
          <Button variant="ghost" onClick={dismiss}>
            Kapat
          </Button>
        ) : null}
      </div>
    </div>
  )
}
