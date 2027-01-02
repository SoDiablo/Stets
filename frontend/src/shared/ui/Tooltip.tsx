/** The app's own tooltip (#181): opens on hover, keyboard focus and tap; Esc, leaving, a press
 * somewhere else or scrolling closes it. What it says must also be in `children` for screen
 * readers, so the bubble itself is hidden from them. */
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import styles from './Tooltip.module.css'

const GAP = 8

export function Tooltip({ text, children }: { text: string; children: ReactNode }) {
  const trigger = useRef<HTMLSpanElement>(null)
  // Opened with a press: a tap inside a <label> moves the focus away at once; stay open then.
  const pressed = useRef(false)
  const [open, setOpen] = useState(false)

  // The top layer (popover) is above dialogs and is never cut off by a scrolling table.
  const place = useCallback((bubble: HTMLSpanElement | null) => {
    if (!bubble || !trigger.current) return
    bubble.showPopover?.()
    const at = trigger.current.getBoundingClientRect()
    const { width, height } = bubble.getBoundingClientRect()
    const left = at.left + (at.width - width) / 2
    const above = at.top - height - GAP
    bubble.style.left = `${Math.max(GAP, Math.min(left, window.innerWidth - width - GAP))}px`
    bubble.style.top = `${above >= GAP ? above : at.bottom + GAP}px`
  }, [])

  useEffect(() => {
    if (!open) return
    const close = () => setOpen(false)
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      event.preventDefault() // only the tooltip closes, not the dialog around it
      event.stopPropagation()
      close()
    }
    const onPress = (event: PointerEvent) => {
      if (!trigger.current?.contains(event.target as Node)) close()
    }
    document.addEventListener('keydown', onKey, true)
    document.addEventListener('pointerdown', onPress, true)
    window.addEventListener('scroll', close, true)
    window.addEventListener('resize', close)
    return () => {
      document.removeEventListener('keydown', onKey, true)
      document.removeEventListener('pointerdown', onPress, true)
      window.removeEventListener('scroll', close, true)
      window.removeEventListener('resize', close)
    }
  }, [open])

  return (
    <span
      ref={trigger}
      className={styles.trigger}
      tabIndex={0}
      onPointerEnter={(event) => {
        if (event.pointerType !== 'touch') setOpen(true)
      }}
      onPointerLeave={(event) => {
        if (event.pointerType !== 'touch') setOpen(false)
      }}
      onFocus={() => {
        pressed.current = false
        setOpen(true)
      }}
      onBlur={() => {
        if (!pressed.current) setOpen(false)
      }}
      onClick={() => {
        pressed.current = true
        setOpen(true)
      }}
    >
      {children}
      {open ? (
        <span ref={place} popover="manual" aria-hidden="true" className={styles.bubble}>
          {text}
        </span>
      ) : null}
    </span>
  )
}
