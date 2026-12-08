import type { ButtonHTMLAttributes, ReactNode, Ref } from 'react'
import { Link, type LinkProps } from 'react-router'
import styles from './Button.module.css'

export type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger'

function classes(variant: ButtonVariant, block: boolean | undefined, extra?: string) {
  return [styles.btn, styles[variant], block ? styles.block : '', extra ?? '']
    .filter(Boolean)
    .join(' ')
}

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant
  /** Leading icon (decorative). */
  icon?: ReactNode
  /** Full width (login form, page actions under 640 px). */
  block?: boolean
  /** While a request runs: disabled, aria-busy and this text (e.g. "Kaydediliyor…"). */
  busy?: boolean
  busyText?: string
}

/**
 * Button text names the action ("Zimmet Ver", "İadeyi Kaydet"); no arrows.
 * `primary` once per area; `danger` only for destructive confirmations.
 */
export function Button({
  variant = 'primary',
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
      className={classes(variant, block, className)}
      disabled={disabled || busy}
      aria-busy={busy || undefined}
      {...rest}
    >
      {busy ? null : icon}
      {busy && busyText ? busyText : children}
    </button>
  )
}

export interface LinkButtonProps extends LinkProps {
  variant?: ButtonVariant
  icon?: ReactNode
  block?: boolean
}

/** A navigation link that looks like a button ("Dashboard'a Dön", "Giriş Yap"). */
export function LinkButton({
  variant = 'primary',
  icon,
  block,
  className,
  children,
  ...rest
}: LinkButtonProps) {
  return (
    <Link className={classes(variant, block, className)} {...rest}>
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
