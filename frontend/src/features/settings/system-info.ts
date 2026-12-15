/**
 * Read-only values shown on the Ayarlar screen (UI-5). The backend does not expose them through
 * an endpoint, so they are kept here, each with the rule and the backend code it mirrors.
 * Change them only together with the backend.
 */
import { version } from '../../../package.json'

/** NFR-05: the session ends after 30 minutes without requests (backend JWT_EXPIRE_MINUTES). */
export const SESSION_IDLE_MINUTES = 30

/** FR-05 / team policy P-01: the rules a new password must meet (auth/schemas.py). */
export const PASSWORD_MIN_LENGTH = 8

export interface SystemRule {
  label: string
  value: string
  /** SRS rule id shown in small text, if there is one. */
  rule?: string
}

export const SYSTEM_RULES: readonly SystemRule[] = [
  // FR-02: AUTH_MAX_FAILED_ATTEMPTS = 3, AUTH_LOCK_MINUTES = 15 (core/config.py).
  { label: 'Hatalı giriş kilidi', value: '3 deneme / 15 dakika', rule: 'FR-02' },
  // BR-06: an omitted due date is issue date + 30 days (assignments/service.py).
  { label: 'Varsayılan zimmet süresi', value: '30 gün', rule: 'BR-06' },
  // FR-30: UPCOMING_WINDOW_DAYS = 3 (facilities/maintenance/service.py).
  { label: 'Yaklaşan bakım uyarısı', value: '3 gün önce', rule: 'FR-30' },
  // Alerts are only stored in the alerts table; the backend sends no e-mail.
  { label: 'Bildirimler', value: 'Yalnızca sistem içi' },
  // APP_TIMEZONE (core/config.py).
  { label: 'Saat dilimi', value: 'Europe/Istanbul' },
  { label: 'Oturum zaman aşımı', value: `${SESSION_IDLE_MINUTES} dakika`, rule: 'NFR-05' },
  { label: 'Uygulama sürümü', value: version },
]

export const APP_VERSION = version
