/**
 * NumberField - the one quantity input of the app (UI-6 / F1).
 *
 * Problems it solves (from the acceptance meeting on 15.12.2026):
 * - The value is a **string while typing**, so the field can be emptied and never shows a
 *   leading zero ("1" stays "1", never "01").
 * - `min` / `max` / `step` are enforced: the +/- buttons clamp, and the value is clamped on blur.
 * - The upper bound is visible ("En fazla: N").
 * - When `max` is small (20 or less) a select with 1..N is offered next to the text field,
 *   but typing stays possible.
 *
 * Usage:
 *
 *   <NumberField label="Miktar" value={quantity} onChange={setQuantity} min={1} max={available} />
 *
 * `value` is a string. `onChange` receives the string as typed (clamped only on blur).
 */
import { useId } from 'react'
import { Field, type FieldProps } from './Field'
import styles from './NumberField.module.css'

/** A select with 1..N is offered when the upper bound is this small or smaller. */
const MAX_SELECT_LIMIT = 20

export interface NumberFieldProps extends Omit<FieldProps, 'children' | 'hint' | 'error'> {
  /** Current value as a string ("" means empty). */
  value: string
  /** Called with the raw text while typing and with the clamped number on blur. */
  onChange: (value: string) => void
  min?: number
  max?: number
  step?: number
  /** Accessible name of the text input (e.g. "Miktar"); the visible label comes from Field. */
  ariaLabel?: string
  disabled?: boolean
  /** Error text below the control. */
  error?: React.ReactNode
  /** Extra help text; the "En fazla: N" hint is added automatically. */
  hint?: React.ReactNode
  /** Called on blur with the clamped number. */
  onBlur?: (value: number) => void
  /**
   * Clamp the value into min..max when the field loses focus (default true).
   *
   * Set it to false when a form schema validates the value itself: then a value outside the
   * range stays as it is, so the schema can show its own message
   * ("Periyot 1 ile 365 gün arasında olmalıdır.").
   */
  clampOnBlur?: boolean
}

/**
 * The text as typed, with the leading zeros removed ("007" -> "7", "0" stays "0").
 *
 * Nothing else is touched: a minus sign, a dot or a letter stays in the field so the form
 * validation can show its own message ("Miktar 1 veya daha büyük tam sayı olmalıdır.").
 */
function sanitize(raw: string): string {
  // Only the leading zeros of a number are removed; "0" itself stays.
  return raw.replace(/^0+(?=\d)/, '')
}

function toNumber(text: string, fallback: number): number {
  const parsed = Number.parseInt(text, 10)
  return Number.isNaN(parsed) ? fallback : parsed
}

function clampNumber(value: number, min: number, max?: number): number {
  const upper = max ?? Number.POSITIVE_INFINITY
  return Math.min(upper, Math.max(min, value))
}

/**
 * The shared quantity input. See the module comment for the details.
 */
export function NumberField({
  value,
  onChange,
  min = 1,
  max,
  step = 1,
  ariaLabel,
  disabled,
  error,
  hint,
  onBlur,
  clampOnBlur = true,
  ...field
}: NumberFieldProps) {
  const generated = useId()
  const inputId = field.id ?? `nf${generated}`
  const text = value

  const current = toNumber(text, min)
  const clamped = clampNumber(current, min, max)

  const commit = (next: string) => {
    onChange(next)
  }

  const stepBy = (delta: number) => {
    const next = clampNumber(clamped + delta * step, min, max)
    const asText = String(next)
    onChange(asText)
  }

  const handleBlur = () => {
    if (text === '') {
      // An empty field falls back to the minimum ("1"), never to 0.
      const asText = String(min)
      onChange(asText)
      onBlur?.(min)
      return
    }
    // A value that is not a plain number is left as it is: the form validation shows its own
    // message ("Miktar 1 veya daha büyük tam sayı olmalıdır.").
    if (!/^\d+$/.test(text)) {
      onBlur?.(clamped)
      return
    }
    // With clampOnBlur the value is pulled into min..max. Without it, a value outside the range
    // stays as it is, so the form schema can report it.
    const parsed = Number.parseInt(text, 10)
    if (!clampOnBlur && (parsed < min || (max !== undefined && parsed > max))) {
      onBlur?.(clamped)
      return
    }
    const asText = String(clamped)
    if (asText !== text) {
      onChange(asText)
    }
    onBlur?.(clamped)
  }

  const selectOptions = max !== undefined && max <= MAX_SELECT_LIMIT ? max : undefined
  const maxHint = max !== undefined ? `En fazla: ${max}` : undefined

  return (
    <Field {...field} id={inputId} error={error} hint={hint ?? maxHint}>
      <div className={styles.wrap}>
        <div className={styles.stepper}>
          <button
            type="button"
            aria-label="Azalt"
            onClick={() => stepBy(-1)}
            disabled={disabled || current <= min}
          >
            −
          </button>
          <input
            id={inputId}
            className={styles.control}
            type="text"
            inputMode="numeric"
            autoComplete="off"
            value={text}
            disabled={disabled}
            aria-label={ariaLabel ?? (typeof field.label === 'string' ? field.label : undefined)}
            aria-invalid={error ? true : undefined}
            onChange={(event) => commit(sanitize(event.target.value))}
            onBlur={handleBlur}
          />
          <button
            type="button"
            aria-label="Artır"
            onClick={() => stepBy(1)}
            disabled={disabled || (max !== undefined && current >= max)}
          >
            +
          </button>
        </div>
        {selectOptions !== undefined ? (
          <select
            className={styles.select}
            aria-label={`${ariaLabel ?? (typeof field.label === 'string' ? field.label : 'Miktar')} - hızlı seçim`}
            disabled={disabled}
            value={text !== '' && Number.parseInt(text, 10) <= selectOptions ? text : ''}
            onChange={(event) => {
              if (event.target.value === '') return
              const asText = String(clampNumber(Number.parseInt(event.target.value, 10), min, max))
              onChange(asText)
            }}
          >
            <option value="">Seç</option>
            {Array.from({ length: selectOptions }, (_, index) => index + 1).map((option) => (
              <option key={option} value={option}>
                {option}
              </option>
            ))}
          </select>
        ) : null}
      </div>
    </Field>
  )
}
