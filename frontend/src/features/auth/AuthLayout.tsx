import type { ReactNode } from 'react'
import { CalendarIcon, PackageIcon, WrenchIcon } from '../../shared/ui/icons'
import { StetsMark } from '../../shared/ui/Logo'
import { PrivacyLinks } from '../privacy/PrivacyLinks'
import { PitchPlan } from './PitchPlan'
import styles from './AuthLayout.module.css'

const VALUE_POINTS = [
  { icon: <PackageIcon />, text: 'Stok ve zimmet tek ekranda' },
  { icon: <CalendarIcon strokeWidth={2} />, text: 'Saha bakımı zamanında' },
  { icon: <WrenchIcon strokeWidth={2} />, text: 'Arızalar kayıt altında' },
]

/**
 * Login and password-reset layout (wireframe 9.1): the "Pafta" brand panel — a technical site
 * plan of a pitch on a two-level grid — and the form on the right.
 */
export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className={styles.login}>
      <section className={styles.brand} aria-labelledby="stets-wordmark">
        <span className={`${styles.reg} ${styles.tl}`} aria-hidden="true" />
        <span className={`${styles.reg} ${styles.tr}`} aria-hidden="true" />
        <span className={`${styles.reg} ${styles.bl}`} aria-hidden="true" />
        <span className={`${styles.reg} ${styles.br}`} aria-hidden="true" />
        <StetsMark size={48} className={styles.mark} />
        <PitchPlan className={styles.plan} />
        <div className={styles.copy}>
          <h1 id="stets-wordmark" className={styles.word}>
            STETS
          </h1>
          <p className={styles.tag}>
            Spor Tesisi ve Ekipman Takip Sistemi. Daha düzenli tesisler, daha verimli spor.
          </p>
          <ul className={styles.points}>
            {VALUE_POINTS.map((point) => (
              <li key={point.text}>
                {point.icon}
                {point.text}
              </li>
            ))}
          </ul>
        </div>
      </section>
      <div className={styles.panel}>
        <main>{children}</main>
        <footer>
          <PrivacyLinks />
        </footer>
      </div>
    </div>
  )
}
