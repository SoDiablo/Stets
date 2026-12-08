import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { ToastContext, type ToastApi, type ToastKind } from './toast-context'
import styles from './Toast.module.css'

const TOAST_MS = 4000

interface ToastItem {
  id: number
  message: string
  kind: ToastKind
}

/** Bottom-right toasts, 4 s each; success = navy (status), error = danger (alert). */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([])
  const nextId = useRef(1)
  const timers = useRef(new Set<number>())

  const show = useCallback((message: string, kind: ToastKind = 'success') => {
    const id = nextId.current++
    setItems((current) => [...current, { id, message, kind }])
    const timer = window.setTimeout(() => {
      timers.current.delete(timer)
      setItems((current) => current.filter((item) => item.id !== id))
    }, TOAST_MS)
    timers.current.add(timer)
  }, [])

  useEffect(() => {
    const pending = timers.current
    return () => pending.forEach((timer) => window.clearTimeout(timer))
  }, [])

  const api = useMemo<ToastApi>(() => ({ show }), [show])

  return (
    <ToastContext value={api}>
      {children}
      {/* The live region exists before any toast, so screen readers announce new ones. */}
      <div className={styles.region} aria-live="polite">
        {items.map((item) => (
          <div
            key={item.id}
            className={item.kind === 'error' ? `${styles.toast} ${styles.error}` : styles.toast}
            role={item.kind === 'error' ? 'alert' : undefined}
          >
            {item.message}
          </div>
        ))}
      </div>
    </ToastContext>
  )
}
