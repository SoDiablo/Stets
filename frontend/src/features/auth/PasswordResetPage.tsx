import { LinkButton } from '../../shared/ui/Button'
import { AuthLayout } from './AuthLayout'
import styles from './LoginPage.module.css'

/** /parola-sifirla — the reset flow (FR-05, D-06) is built in M2-KUS-02. */
export function PasswordResetPage() {
  return (
    <AuthLayout>
      <title>Parola sıfırlama — STETS</title>
      <div className={styles.form}>
        <h2>Parola sıfırlama</h2>
        <p className={styles.lead}>
          E-posta ile parola sıfırlama bir sonraki sürümde eklenecek. Şimdilik yöneticinize
          başvurun.
        </p>
        <LinkButton variant="secondary" to="/giris" block>
          Giriş Sayfasına Dön
        </LinkButton>
      </div>
    </AuthLayout>
  )
}
