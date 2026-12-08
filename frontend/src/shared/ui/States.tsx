/**
 * Page and list states (design reference §7). Every list and page uses these:
 * loading → Skeleton, no data → EmptyState, filtered → NoResults, failure → ErrorState,
 * no permission → ForbiddenState, expired session → SessionExpired.
 */
import type { ReactNode } from 'react'
import { Button, LinkButton } from './Button'
import { ClockIcon, EmptyBoxIcon, ErrorIcon, LockIcon, SearchIcon } from './icons'
import styles from './States.module.css'

export interface EmptyStateProps {
  icon?: ReactNode
  title: string
  /** One sentence. */
  children?: ReactNode
  /** Primary action, only if the role may create ("Yeni Ürün Ekle"). */
  action?: ReactNode
  /** Live-region role for states that appear after an action (errors). */
  role?: 'alert' | 'status'
  /** Heading level: 2 directly under the page title, 3 inside a card that has its own title. */
  level?: 2 | 3
}

export function EmptyState({
  icon = <EmptyBoxIcon />,
  title,
  children,
  action,
  role,
  level = 2,
}: EmptyStateProps) {
  const Heading = level === 3 ? 'h3' : 'h2'
  return (
    <div className={styles.empty} role={role}>
      {icon}
      <Heading className={styles.title}>{title}</Heading>
      {children !== undefined ? <p>{children}</p> : null}
      {action}
    </div>
  )
}

export interface NoResultsProps {
  /** The search text, quoted in the message. */
  query?: string
  noun?: string
  onClear: () => void
}

/** Empty because of filters: "Sonuç bulunamadı" + "Filtreleri Temizle". */
export function NoResults({ query, noun = 'kayıt', onClear }: NoResultsProps) {
  return (
    <EmptyState
      icon={<SearchIcon strokeWidth={1.5} />}
      title="Sonuç bulunamadı"
      action={
        <Button variant="secondary" onClick={onClear}>
          Filtreleri Temizle
        </Button>
      }
    >
      {query ? `"${query}" için eşleşen ${noun} yok.` : `Seçilen filtrelere uyan ${noun} yok.`}{' '}
      Filtreleri temizleyip tekrar deneyin.
    </EmptyState>
  )
}

export interface ErrorStateProps {
  title?: string
  /** Cause in plain words. */
  children?: ReactNode
  onRetry?: () => void
}

export function ErrorState({
  title = 'Liste yüklenemedi',
  children = 'Sunucuya ulaşılamadı. Bağlantınızı kontrol edip tekrar deneyin.',
  onRetry,
}: ErrorStateProps) {
  return (
    <EmptyState
      icon={<ErrorIcon className={styles.errorIcon} />}
      title={title}
      role="alert"
      action={
        onRetry ? (
          <Button variant="secondary" onClick={onRetry}>
            Tekrar Dene
          </Button>
        ) : undefined
      }
    >
      {children}
    </EmptyState>
  )
}

export function ForbiddenState() {
  return (
    <EmptyState
      icon={<LockIcon />}
      title="Bu sayfaya erişim yetkiniz yok"
      action={
        <LinkButton variant="secondary" to="/">
          Dashboard'a Dön
        </LinkButton>
      }
    >
      Bu işlem rolünüz için tanımlı değil. Gerekirse yöneticinize başvurun.
    </EmptyState>
  )
}

export function SessionExpired() {
  return (
    <EmptyState
      icon={<ClockIcon />}
      title="Oturumunuz sona erdi"
      action={<LinkButton to="/giris">Giriş Yap</LinkButton>}
    >
      30 dakika işlem yapılmadığı için çıkış yapıldı. Devam etmek için tekrar giriş yapın.
    </EmptyState>
  )
}

export interface SkeletonProps {
  /** Number of lines (match the final layout roughly). */
  lines?: number
  label?: string
}

const SKELETON_WIDTHS = ['60%', '100%', '80%', '70%', '90%', '65%']

/** Loading placeholder; never a full-page spinner. */
export function Skeleton({ lines = 4, label = 'Yükleniyor' }: SkeletonProps) {
  return (
    <div className={styles.skeleton} aria-busy="true" aria-live="polite">
      <span className="visually-hidden">{label}…</span>
      {Array.from({ length: lines }, (_, i) => (
        <div
          key={i}
          className={styles.skel}
          style={{ width: SKELETON_WIDTHS[i % SKELETON_WIDTHS.length] }}
        />
      ))}
    </div>
  )
}
