import { useEffect, useId, useRef, type ReactNode } from 'react'
import { Button } from './Button'
import styles from './Modal.module.css'

export interface ModalProps {
  open: boolean
  /** Called for Esc, a click on the backdrop and "Vazgeç". */
  onClose: () => void
  /** States the question or the task ("Ürün pasife alınsın mı?", "Yeni Ürün Ekle"). */
  title: string
  children: ReactNode
  /** Buttons: "Vazgeç" (secondary) + action verb (primary or danger). */
  footer?: ReactNode
  /** 820 px instead of 480 px, for a form with cards. */
  wide?: boolean
}

/**
 * Dialog on the native <dialog> element: the page behind is inert (focus stays inside), Esc
 * closes, and focus returns to the element that opened it. Max width 480 px (`wide`: 820 px).
 */
export function Modal({ open, onClose, title, children, footer, wide }: ModalProps) {
  const ref = useRef<HTMLDialogElement>(null)
  const returnFocus = useRef<HTMLElement | null>(null)
  const titleId = useId()

  useEffect(() => {
    const dialog = ref.current
    if (!dialog) return
    if (open && !dialog.open) {
      returnFocus.current = document.activeElement as HTMLElement | null
      dialog.showModal()
    } else if (!open && dialog.open) {
      dialog.close()
      returnFocus.current?.focus()
    }
  }, [open])

  // Closing by unmounting (e.g. the page changes) must also return focus.
  useEffect(() => () => returnFocus.current?.focus(), [])

  return (
    <dialog
      ref={ref}
      className={wide ? `${styles.dialog} ${styles.wide}` : styles.dialog}
      aria-labelledby={titleId}
      onCancel={(event) => {
        // Esc: keep React in control of `open`.
        event.preventDefault()
        onClose()
      }}
      onClick={(event) => {
        // A click on the dialog element itself (not its content) is a click on the backdrop.
        if (event.target === event.currentTarget) onClose()
      }}
    >
      {open ? (
        <>
          <header className={styles.header}>
            <h2 id={titleId}>{title}</h2>
          </header>
          <div className={styles.body}>{children}</div>
          {footer ? <footer className={styles.footer}>{footer}</footer> : null}
        </>
      ) : null}
    </dialog>
  )
}

export interface ConfirmDialogProps {
  open: boolean
  title: string
  /** The consequence, in one or two sentences. */
  children: ReactNode
  /** Action verb ("Pasife Al"). */
  confirmLabel: string
  /** `danger` for destructive or deactivating actions. */
  tone?: 'primary' | 'danger'
  busy?: boolean
  onConfirm: () => void
  onCancel: () => void
}

export function ConfirmDialog({
  open,
  title,
  children,
  confirmLabel,
  tone = 'danger',
  busy = false,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  return (
    <Modal
      open={open}
      onClose={onCancel}
      title={title}
      footer={
        <>
          <Button variant="secondary" onClick={onCancel} disabled={busy}>
            Vazgeç
          </Button>
          <Button variant={tone} onClick={onConfirm} busy={busy} busyText={`${confirmLabel}…`}>
            {confirmLabel}
          </Button>
        </>
      }
    >
      <p>{children}</p>
    </Modal>
  )
}
