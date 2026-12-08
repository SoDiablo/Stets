import type { ButtonHTMLAttributes, ReactNode, Ref } from 'react'
import { Link, type LinkProps } from 'react-router'
import styles from './Button.module.css'

export type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger'
/** `lg` = 44 px, for the login form only; everything in the shell is `md` (38 px). */
export type ButtonSize = 'md' | 'lg'

function classes(
  variant: ButtonVariant,
  size: ButtonSize,
  block: boolean | undefined,
  extra?: string,
) {
  return [
    styles.btn,
    styles[variant],
    size === 'lg' ? styles.lg : '',
    block ? styles.block : '',
    extra ?? '',
  ]
    .filter(Boolean)
    .join(' ')
}

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant
  size?: ButtonSize
  /** Leading icon (decorative). */
  icon?: ReactNode
  /** Full width (login form, page actions under 640 px). */
  block?: boolean
  /** While a request runs: disabled, aria-busy, a spinner and this text ("Kaydediliyor…"). */
  busy?: boolean
  busyText?: string
}

/**
 * Button text names the action ("Zimmet Ver", "İadeyi Kaydet"); no arrows.
 * `primary` once per area; `danger` only for destructive confirmations.
 */
export function Button({
  variant = 'primary',
  size = 'md',
  icon,
  block,
  busy = false,
  busyText,
  type = 'button',
  disabled,
  className,
  children,
  ...rest
}: ButtonProps) {
  return (
    <button
      type={type}
      className={classes(variant, size, block, className)}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
      {...rest}
    >
      {busy ? <span className={styles.spinner} aria-hidden="true" /> : icon}
      {busy && busyText ? busyText : children}
    </button>
  )
}

export interface LinkButtonProps extends LinkProps {
  variant?: ButtonVariant
  size?: ButtonSize
  icon?: ReactNode
  block?: boolean
}

/** A navigation link that looks like a button ("Dashboard'a Dön", "Giriş Yap"). */
export function LinkButton({
  variant = 'primary',
  size = 'md',
  icon,
  block,
  className,
  children,
  ...rest
}: LinkButtonProps) {
  return (
    <Link className={classes(variant, size, block, className)} {...rest}>
      {icon}
      {children}
    </Link>
  )
}

export interface IconButtonProps extends Omit<
  ButtonHTMLAttributes<HTMLButtonElement>,
  'aria-label'
> {
  /** Turkish label for screen readers and the tooltip (required). */
  label: string
  children: ReactNode
  ref?: Ref<HTMLButtonElement>
}

/** 32 px square icon button; always labelled. */
export function IconButton({
  label,
  type = 'button',
  className,
  children,
  ...rest
}: IconButtonProps) {
  return (
    <button
      type={type}
      className={[styles.iconBtn, className ?? ''].filter(Boolean).join(' ')}
      aria-label={label}
      title={label}
      {...rest}
    >
      {children}
    </button>
  )
}
