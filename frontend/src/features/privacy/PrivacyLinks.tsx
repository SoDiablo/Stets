import { Link } from 'react-router'
import styles from './Privacy.module.css'

/** In the footer of every page, and under the login and registration forms (#178). */
export function PrivacyLinks() {
  return (
    <nav className={styles.links} aria-label="Yasal metinler">
      <Link to="/kvkk">KVKK Aydınlatma Metni</Link>
      <Link to="/gizlilik">Gizlilik Politikası</Link>
    </nav>
  )
}
