/**
 * SearchSelect - pick one record by typing (ARIA combobox): the list is asked from the server
 * 300 ms after typing stops. ↑/↓ move, Enter picks, Esc clears; the mouse works too.
 *
 * It only reports the choice; the caller shows what is chosen (e.g. a person card).
 */
import { keepPreviousData, useQuery, type QueryKey } from '@tanstack/react-query'
import { useId, useState, type KeyboardEvent, type ReactNode } from 'react'
import type { Page } from '../api/client'
import { useDebounce } from '../hooks/useDebounce'
import { Field, Input } from './Field'
import styles from './SearchSelect.module.css'

const MIN_SEARCH = 2

export interface SearchSelectProps<T> {
  label: string
  placeholder: string
  /** Shown while nothing is typed. */
  hint?: ReactNode
  error?: ReactNode
  /** Prefix of the query key; the searched text is added. */
  queryKey: QueryKey
  search: (text: string, signal: AbortSignal) => Promise<Page<T>>
  itemKey: (item: T) => number
  renderItem: (item: T) => ReactNode
  onSelect: (item: T) => void
  /** Called when typing starts: the earlier choice must not be used by accident. */
  onType?: () => void
}

export function SearchSelect<T>({
  label,
  placeholder,
  hint,
  error,
  queryKey,
  search,
  itemKey,
  renderItem,
  onSelect,
  onType,
}: SearchSelectProps<T>) {
  const listId = useId()
  const [text, setText] = useState('')
  const [active, setActive] = useState(0)
  const typed = text.trim()
  const debounced = useDebounce(typed)
  const searching = typed.length >= MIN_SEARCH
  const results = useQuery({
    queryKey: [...queryKey, debounced],
    queryFn: ({ signal }) => search(debounced, signal),
    enabled: searching && debounced.length >= MIN_SEARCH,
    placeholderData: keepPreviousData,
  })
  // While the answer for the typed text is on its way, the old list is shown but cannot be picked.
  const fresh = debounced === typed && !results.isPlaceholderData
  const items = searching ? (results.data?.items ?? []) : []
  const total = results.data?.total ?? 0

  const pick = (item: T) => {
    setText('')
    onSelect(item)
  }

  const onKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    if (!text) return
    if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
      event.preventDefault()
      if (items.length === 0) return
      const next = (active + (event.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length
      setActive(next)
      document.getElementById(`${listId}-${next}`)?.scrollIntoView?.({ block: 'nearest' })
    } else if (event.key === 'Enter') {
      // Never submits the form around it.
      event.preventDefault()
      if (fresh && items[active]) pick(items[active])
    } else if (event.key === 'Escape') {
      // Clears the search first; a second Esc closes the dialog around it.
      event.preventDefault()
      setText('')
    }
  }

  let status: ReactNode = hint
  if (text && !searching) status = `Aramak için en az ${MIN_SEARCH} karakter yazın.`
  else if (searching && results.isError) status = 'Arama yapılamadı. Tekrar deneyin.'
  else if (searching && (!fresh || results.isPending)) status = 'Aranıyor…'
  else if (searching && items.length === 0) status = 'Bu aramaya uyan kayıt yok.'
  else if (searching && total > items.length)
    status = `${total} sonuçtan ilk ${items.length} tanesi. Aramayı daraltın.`
  else if (searching) status = `${items.length} sonuç. Seçmek için ↑ ↓ ve Enter.`

  return (
    <Field label={label} error={error} hint={<span role="status">{status}</span>}>
      <Input
        role="combobox"
        aria-expanded={items.length > 0}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={items[active] ? `${listId}-${active}` : undefined}
        autoComplete="off"
        spellCheck={false}
        placeholder={placeholder}
        value={text}
        onChange={(event) => {
          setText(event.target.value)
          setActive(0)
          onType?.()
        }}
        onKeyDown={onKeyDown}
      />
      <ul
        id={listId}
        role="listbox"
        aria-label={`${label} sonuçları`}
        className={styles.list}
        hidden={items.length === 0}
      >
        {items.map((item, index) => (
          <li
            key={itemKey(item)}
            id={`${listId}-${index}`}
            role="option"
            aria-selected={index === active}
            aria-disabled={!fresh}
            className={styles.option}
            onMouseEnter={() => setActive(index)}
            // Keeps the focus in the input.
            onMouseDown={(event) => event.preventDefault()}
            onClick={() => fresh && pick(item)}
          >
            {renderItem(item)}
          </li>
        ))}
      </ul>
    </Field>
  )
}
