/**
 * Ayarlar - screen Ayarlar, route /ayarlar (UI-5, #101). Owner: Kusai (SoDiablo).
 * Profile (read-only), password change (FR-05), session (NFR-05), system rules (Yonetici only,
 * read-only) and about. Nothing here edits a business rule.
 */
import { useState, type ReactNode } from 'react'
import { useAuth, usePermission } from '../../shared/hooks/useAuth'
import { InstallApp } from '../../shared/pwa/InstallApp'
import { useInstallOption } from '../../shared/pwa/install'
import { roleLabel } from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { LogoutIcon } from '../../shared/ui/icons'
import { Page } from '../../shared/ui/Page'
import { ControllerCard } from '../privacy/ControllerCard'
import { PasswordChangeCard } from './PasswordChangeCard'
import { APP_VERSION, SESSION_IDLE_MINUTES, SYSTEM_RULES } from './system-info'
import styles from './SettingsPage.module.css'

export function SettingsPage() {
  const { hasRole } = usePermission()
  return (
    <Page title="Ayarlar">
      <div className={styles.grid}>
        <div className={styles.column}>
          <ProfileCard />
          <PasswordChangeCard />
          {hasRole('YONETICI') ? <ControllerCard /> : null}
        </div>
        <div className={styles.column}>
          <SessionCard />
          <InstallCard />
          {hasRole('YONETICI') ? <SystemRulesCard /> : null}
          <AboutCard />
        </div>
      </div>
    </Page>
  )
}

function InfoList({ children, label }: { children: ReactNode; label: string }) {
  return (
    <dl className={styles.info} aria-label={label}>
      {children}
    </dl>
  )
}

function InfoRow({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div className={styles.row}>
      <dt>{term}</dt>
      <dd>{children}</dd>
    </div>
  )
}

function ProfileCard() {
  const { user } = useAuth()
  if (!user) return null
  return (
    <Card title="Profil" padded>
      <InfoList label="Profil bilgileri">
        <InfoRow term="Ad soyad">{user.full_name}</InfoRow>
        <InfoRow term="E-posta">{user.email}</InfoRow>
        <InfoRow term="Rol">
          <Badge tone="info">{roleLabel[user.role.role_name]}</Badge>
        </InfoRow>
        {/* A passive account gets 401 on every request (BR-16), so whoever sees this is active. */}
        <InfoRow term="Hesap durumu">
          <Badge tone="success">Aktif</Badge>
        </InfoRow>
      </InfoList>
      <p className={styles.note}>
        Ad, e-posta ve rol değişiklikleri için sistem yöneticisine başvurun.
      </p>
    </Card>
  )
}

function SessionCard() {
  const { logout } = useAuth()
  const [busy, setBusy] = useState(false)
  // RequireAuth sends the browser to /giris as soon as the session is gone.
  const handleLogout = async () => {
    setBusy(true)
    await logout()
  }
  return (
    <Card title="Oturum" padded>
      <p className={styles.text}>
        Oturumunuz {SESSION_IDLE_MINUTES} dakika hareketsizlikten sonra kapanır.
      </p>
      <Button
        variant="secondary"
        icon={<LogoutIcon />}
        busy={busy}
        busyText="Çıkış yapılıyor…"
        onClick={handleLogout}
      >
        Tüm oturumu kapat
      </Button>
    </Card>
  )
}

function InstallCard() {
  // Nothing to offer: already installed, or the browser cannot install it.
  if (useInstallOption() === null) return null
  return (
    <Card title="Uygulama" padded>
      <InstallApp />
    </Card>
  )
}

function SystemRulesCard() {
  return (
    <Card title="Sistem Kuralları" padded>
      <InfoList label="Sistem kuralları">
        {SYSTEM_RULES.map((item) => (
          <InfoRow key={item.label} term={item.label}>
            {item.value}
            {item.rule ? <span className={styles.ruleId}>({item.rule})</span> : null}
          </InfoRow>
        ))}
      </InfoList>
      <p className={styles.note}>Bu değerler SRS kurallarından gelir ve buradan değiştirilemez.</p>
    </Card>
  )
}

function AboutCard() {
  return (
    <Card title="Hakkında" padded>
      <InfoList label="Uygulama bilgileri">
        <InfoRow term="Uygulama">STETS - Spor Tesisi ve Ekipman Takip Sistemi</InfoRow>
        <InfoRow term="Ekip">Diamond Code</InfoRow>
        <InfoRow term="Gereksinimler">MATRİS SRS v1.0</InfoRow>
        <InfoRow term="Sürüm">{APP_VERSION}</InfoRow>
      </InfoList>
    </Card>
  )
}
