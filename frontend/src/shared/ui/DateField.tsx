/**
 * Date and time inputs that look the same in every browser language: GG.AA.YYYY and 24-hour SS:DD.
 * They are used like a native input - `value` / `onChange(event.target.value)` or
 * `{...register('ends_on')}` - with the native values: "YYYY-MM-DD", "YYYY-MM-DDTHH:mm" (local),
 * "HH:mm", or "". A text that is no date has the value "" and a message below the field, and its
 * form cannot be sent, so a mistyped date is never saved as "no date".
 */
import {
  useEffect,
  useId,
  useImperativeHandle,
  useLayoutEffect,
  useRef,
  useState,
  type ChangeEvent,
  type FocusEvent,
  type Ref,
  type RefObject,
} from 'react'
import { createPortal } from 'react-dom'
import { Calendar } from './Calendar'
import styles from './DateField.module.css'
import { complete, mask, PLACEHOLDER, read, toText, type DateKind } from './date-text'
import type { InputProps } from './Field'
import fieldStyles from './Field.module.css'
import { useFieldControl } from './field-context'
import { CalendarIcon } from './icons'

export type DateInputProps = Omit<InputProps, 'type'>

/** What react-hook-form (or any `ref`) gets: reads and writes the value, focuses the text. */
function createHandle(
  input: RefObject<HTMLInputElement | null>,
  latest: RefObject<string>,
  show: (value: string) => void,
  name: string | undefined,
) {
  return {
    name,
    type: 'text',
    get value() {
      return latest.current
    },
    set value(next: string) {
      const value = next ?? ''
      if (value === latest.current) return
      latest.current = value
      show(value)
    },
    focus: () => input.current?.focus(),
    select: () => input.current?.select(),
  }
}

function MaskedInput({
  kind,
  ref,
  className,
  value: given,
  defaultValue,
  onChange,
  onFocus,
  onBlur,
  min,
  max,
  step,
  ...rest
}: DateInputProps & { kind: DateKind }) {
  const a11y = useFieldControl(rest)
  const input = useRef<HTMLInputElement>(null)
  const problemId = useId()
  const listId = useId()
  const [button, setButton] = useState<HTMLButtonElement | null>(null)
  const [open, setOpen] = useState(false)
  const [focused, setFocused] = useState(false)
  const [own, setOwn] = useState(String(defaultValue ?? ''))
  /** The text while it is being typed, or one that is not a usable date; null: show the value. */
  const [draft, setDraft] = useState<string | null>(null)
  const caret = useRef<number | null>(null)

  const value = given === undefined ? own : String(given ?? '')
  const text = draft !== null && (focused || value === '') ? draft : toText(value)
  const limits = {
    min: min === undefined ? undefined : String(min),
    max: max === undefined ? undefined : String(max),
    step: step === undefined ? undefined : Number(step),
  }
  const { value: readable, problem } = read(text, kind, limits)
  const unusable = Boolean(problem) && !readable
  const complaint = problem && (!focused || text.length >= PLACEHOLDER[kind].length)
  // The form's own message about a real date says more than "En geç …".
  const shown = complaint && (unusable || !a11y['aria-invalid']) ? problem : null

  const latest = useRef(value)
  useLayoutEffect(() => {
    latest.current = value
  })
  // One object for the life of the field: react-hook-form registers again when it changes.
  const handle = useRef<ReturnType<typeof createHandle>>(null)
  useImperativeHandle(ref as Ref<unknown>, () => {
    handle.current ??= createHandle(
      input,
      latest,
      (next) => {
        setOwn(next)
        setDraft(null)
      },
      rest.name,
    )
    return handle.current
  })

  const emit = (next: string) => {
    latest.current = next
    setOwn(next)
    const target = { name: rest.name, type: 'text', value: next }
    onChange?.({ type: 'change', target, currentTarget: target } as ChangeEvent<HTMLInputElement>)
  }
  const write = (next: string) => {
    setDraft(next)
    const typed = read(next, kind, limits).value
    if (typed !== latest.current) emit(typed)
  }

  // The mask may add a separator: keep the cursor behind the same digit.
  useLayoutEffect(() => {
    if (caret.current === null || document.activeElement !== input.current) return
    input.current?.setSelectionRange(caret.current, caret.current)
    caret.current = null
  })

  useEffect(() => {
    const form = input.current?.form
    if (!form || !unusable) return
    const stop = (event: Event) => {
      event.preventDefault()
      event.stopImmediatePropagation()
      input.current?.focus()
      setFocused(false) // shows the message right away
    }
    form.addEventListener('submit', stop, true)
    return () => form.removeEventListener('submit', stop, true)
  }, [unusable])

  const describedBy =
    [shown && problemId, a11y['aria-describedby']].filter(Boolean).join(' ') || undefined
  const times = kind === 'time' ? 86_400 / Math.max(limits.step ?? 0, 1800) : 0

  return (
    <span className={[styles.wrap, className].filter(Boolean).join(' ')}>
      <span className={styles.box}>
        <input
          placeholder={PLACEHOLDER[kind]}
          autoComplete="off"
          {...rest}
          {...a11y}
          ref={input}
          type="text"
          inputMode="numeric"
          className={fieldStyles.control}
          list={times ? listId : undefined}
          value={text}
          aria-describedby={describedBy}
          aria-invalid={shown ? true : a11y['aria-invalid']}
          onChange={(event) => {
            const typed = event.target.value
            const at = event.target.selectionStart ?? typed.length
            const next = mask(typed, kind, typed.length < text.length)
            caret.current = at >= typed.length ? next.length : at
            write(next)
          }}
          onFocus={(event) => {
            setFocused(true)
            onFocus?.(event)
          }}
          onBlur={(event) => {
            setFocused(false)
            const next = complete(text, kind)
            if (next !== text) write(next)
            if (value || read(next, kind, limits).value) setDraft(null)
            const target = { name: rest.name, type: 'text', value: latest.current }
            onBlur?.({ ...event, type: 'blur', target } as FocusEvent<HTMLInputElement>)
          }}
        />
        {kind === 'time' ? null : (
          <button
            ref={setButton}
            type="button"
            className={styles.open}
            aria-label="Takvimi aç"
            aria-haspopup="dialog"
            aria-expanded={open}
            disabled={rest.disabled}
            onClick={() => setOpen(true)}
          >
            <CalendarIcon />
          </button>
        )}
      </span>
      {times ? (
        <datalist id={listId}>
          {Array.from({ length: times }, (_, index) => {
            const minutes = (index * 1440) / times
            const label = `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`
            return <option key={label} value={label} />
          })}
        </datalist>
      ) : null}
      {shown ? (
        <span id={problemId} className={fieldStyles.error} role="alert">
          {shown}
        </span>
      ) : null}
      {open && button
        ? createPortal(
            <Calendar
              value={value}
              withTime={kind === 'datetime'}
              min={limits.min}
              max={limits.max}
              anchor={button}
              onPick={(next) => {
                setDraft(null)
                emit(next)
              }}
              onClose={() => setOpen(false)}
            />,
            document.body,
          )
        : null}
    </span>
  )
}

/** GG.AA.YYYY with a Turkish calendar; value "YYYY-MM-DD". */
export function DateInput(props: DateInputProps) {
  return <MaskedInput kind="date" {...props} />
}

/** GG.AA.YYYY SS:DD with a Turkish calendar; value "YYYY-MM-DDTHH:mm" (local time). */
export function DateTimeInput(props: DateInputProps) {
  return <MaskedInput kind="datetime" {...props} />
}

/** 24-hour SS:DD; value "HH:mm". `step={3600}` allows whole hours only. */
export function TimeInput(props: DateInputProps) {
  return <MaskedInput kind="time" {...props} />
}
