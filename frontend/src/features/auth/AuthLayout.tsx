import type { ReactNode } from 'react'
import { RunnerIcon } from '../../shared/ui/icons'
import styles from './AuthLayout.module.css'

/** Left navy panel with the pitch-line motif; right: the form (wireframe 9.1). */
export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className={styles.login}>
      <div className={styles.pitch}>
        <div className={styles.brandMark}>
          <RunnerIcon />
        </div>
        <h1>STETS</h1>
        <p>Spor Tesisi ve Ekipman Takip Sistemi. Daha düzenli tesisler, daha verimli spor.</p>
      </div>
      <main className={styles.panel}>{children}</main>
    </div>
  )
}
