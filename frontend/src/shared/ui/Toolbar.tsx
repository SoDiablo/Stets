import { useEffect, useRef, type ReactNode } from 'react'
import { SearchIcon } from './icons'
import styles from './Toolbar.module.css'

const SEARCH_DEBOUNCE_MS = 300

export interface SearchInputProps {
  /** Initial text. To clear it from outside ("Filtreleri Temizle"), change the `key`. */
  defaultValue?: string
  /** Called 300 ms after typing stops (design reference §4). */
  onSearch: (value: string) => void
  placeholder: string
  /** Accessible name ("Ürün ara"). */
  label: string
  className?: string
}

/** Search box with icon; reports the text debounced by 300 ms. */
export function SearchInput({
  defaultValue = '',
  onSearch,
  placeholder,
  label,
  className,
}: SearchInputProps) {
  const timer = useRef<number | undefined>(undefined)

  useEffect(() => () => window.clearTimeout(timer.current), [])

  return (
    <div className={[styles.search, className ?? ''].filter(Boolean).join(' ')}>
      <SearchIcon />
      <input
        type="search"
        name="q"
        defaultValue={defaultValue}
        placeholder={placeholder}
        aria-label={label}
        onChange={(event) => {
          const text = event.target.value
          window.clearTimeout(timer.current)
          timer.current = window.setTimeout(() => onSearch(text.trim()), SEARCH_DEBOUNCE_MS)
        }}
      />
    </div>
  )
}

export interface ToolbarProps {
  children: ReactNode
}

/** Row above a table: SearchInput + filter <Select>s ("Tüm Kategoriler"); filters apply at once. */
export function Toolbar({ children }: ToolbarProps) {
  return <div className={styles.toolbar}>{children}</div>
}
