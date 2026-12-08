import { useId, useRef, type KeyboardEvent, type ReactNode } from 'react'
import styles from './Tabs.module.css'

export interface TabItem<K extends string> {
  key: K
  label: ReactNode
}

export interface TabsProps<K extends string> {
  tabs: readonly TabItem<K>[]
  value: K
  onChange: (key: K) => void
  /** Accessible name of the tab list ("Stok Yönetimi bölümleri"). */
  label: string
  /** Prefix for tab/panel ids; panels use `tabPanelId(idPrefix, key)`. */
  idPrefix?: string
}

/**
 * Underline tabs with `role="tablist"`. Arrow keys, Home and End move between tabs
 * (automatic activation). Render the active panel with <TabPanel>.
 */
export function Tabs<K extends string>({ tabs, value, onChange, label, idPrefix }: TabsProps<K>) {
  const generated = useId()
  const prefix = idPrefix ?? `t${generated}`
  const refs = useRef(new Map<K, HTMLButtonElement>())

  const move = (event: KeyboardEvent<HTMLDivElement>) => {
    const index = tabs.findIndex((tab) => tab.key === value)
    const last = tabs.length - 1
    const next =
      event.key === 'ArrowRight'
        ? index === last
          ? 0
          : index + 1
        : event.key === 'ArrowLeft'
          ? index === 0
            ? last
            : index - 1
          : event.key === 'Home'
            ? 0
            : event.key === 'End'
              ? last
              : -1
    if (next < 0) return
    event.preventDefault()
    const key = tabs[next].key
    onChange(key)
    refs.current.get(key)?.focus()
  }

  return (
    <div className={styles.tabs} role="tablist" aria-label={label} onKeyDown={move}>
      {tabs.map((tab) => {
        const selected = tab.key === value
        return (
          <button
            key={tab.key}
            ref={(node) => {
              if (node) refs.current.set(tab.key, node)
              else refs.current.delete(tab.key)
            }}
            type="button"
            role="tab"
            className={styles.tab}
            id={`${prefix}-tab-${tab.key}`}
            aria-selected={selected}
            aria-controls={`${prefix}-panel-${tab.key}`}
            tabIndex={selected ? 0 : -1}
            onClick={() => onChange(tab.key)}
          >
            {tab.label}
          </button>
        )
      })}
    </div>
  )
}

export interface TabPanelProps {
  idPrefix: string
  tabKey: string
  children: ReactNode
}

/** Panel for the active tab; pass the same `idPrefix` as <Tabs>. */
export function TabPanel({ idPrefix, tabKey, children }: TabPanelProps) {
  return (
    <div
      role="tabpanel"
      id={`${idPrefix}-panel-${tabKey}`}
      aria-labelledby={`${idPrefix}-tab-${tabKey}`}
    >
      {children}
    </div>
  )
}
