import {
  useId,
  type InputHTMLAttributes,
  type ReactNode,
  type Ref,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from 'react'
import { FieldContext, useFieldControl } from './field-context'
import styles from './Field.module.css'

export interface FieldProps {
  label: ReactNode
  /** Help text below the control (12, muted). */
  hint?: ReactNode
  /** Error text below the control; marks the control aria-invalid. */
  error?: ReactNode
  /** Id for the control (generated if omitted). */
  id?: string
  className?: string
  children: ReactNode
}

/**
 * Label above, help text and error below (design reference §4). The control inside gets `id`,
 * `aria-invalid` and `aria-describedby` automatically:
 *
 *   <Field label="Ürün adı" error={errors.name?.message}>
 *     <Input {...register('name')} />
 *   </Field>
 */
export function Field({ label, hint, error, id, className, children }: FieldProps) {
  const generated = useId()
  const controlId = id ?? `f${generated}`
  const hintId = hint ? `${controlId}-hint` : undefined
  const errorId = error ? `${controlId}-error` : undefined
  const describedBy = [errorId, hintId].filter(Boolean).join(' ') || undefined

  return (
    <FieldContext value={{ id: controlId, describedBy, invalid: Boolean(error) }}>
      <div className={[styles.field, className ?? ''].filter(Boolean).join(' ')}>
        <label className={styles.label} htmlFor={controlId}>
          {label}
        </label>
        {children}
        {hint ? (
          <span className={styles.hint} id={hintId}>
            {hint}
          </span>
        ) : null}
        {error ? (
          <span className={styles.error} id={errorId}>
            {error}
          </span>
        ) : null}
      </div>
    </FieldContext>
  )
}

function cx(...names: (string | undefined | false)[]) {
  return names.filter(Boolean).join(' ')
}

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  ref?: Ref<HTMLInputElement>
}

/** 40 px text input. Use `type="date"` for dates (DateInput). */
export function Input({ className, ...rest }: InputProps) {
  const a11y = useFieldControl(rest)
  return <input className={cx(styles.control, className)} {...rest} {...a11y} />
}

/** Native date input (value `YYYY-MM-DD`); the browser shows it in the user's locale. */
export function DateInput(props: Omit<InputProps, 'type'>) {
  return <Input type="date" {...props} />
}

export interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  ref?: Ref<HTMLSelectElement>
}

export function Select({ className, children, ...rest }: SelectProps) {
  const a11y = useFieldControl(rest)
  return (
    <select className={cx(styles.control, className)} {...rest} {...a11y}>
      {children}
    </select>
  )
}

export interface TextareaProps extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  ref?: Ref<HTMLTextAreaElement>
}

export function Textarea({ className, ...rest }: TextareaProps) {
  const a11y = useFieldControl(rest)
  return <textarea className={cx(styles.control, styles.textarea, className)} {...rest} {...a11y} />
}

export interface StepperProps {
  value: number
  onChange: (value: number) => void
  min?: number
  max?: number
  /** Accessible name when the stepper is not inside a <Field>. */
  label?: string
  disabled?: boolean
}

/** Quantity input with − / + buttons ("Miktar"). */
export function Stepper({ value, onChange, min = 1, max, label, disabled }: StepperProps) {
  const a11y = useFieldControl({})
  const clamp = (next: number) => Math.min(max ?? Number.POSITIVE_INFINITY, Math.max(min, next))
  return (
    <div className={styles.stepper}>
      <button
        type="button"
        aria-label="Azalt"
        onClick={() => onChange(clamp(value - 1))}
        disabled={disabled || value <= min}
      >
        −
      </button>
      <input
        className={styles.control}
        inputMode="numeric"
        value={value}
        aria-label={a11y.id ? undefined : label}
        disabled={disabled}
        onChange={(event) => {
          const parsed = Number.parseInt(event.target.value, 10)
          onChange(Number.isNaN(parsed) ? min : clamp(parsed))
        }}
        {...a11y}
      />
      <button
        type="button"
        aria-label="Artır"
        onClick={() => onChange(clamp(value + 1))}
        disabled={disabled || (max !== undefined && value >= max)}
      >
        +
      </button>
    </div>
  )
}

export interface SwitchProps {
  checked: boolean
  onChange: (checked: boolean) => void
  /** Accessible name ("Hesap durumu"). */
  label: string
  disabled?: boolean
}

/**
 * Active/passive toggle. When switching *off* a protected record, ask first with
 * ConfirmDialog (design reference §4) — the switch itself does not confirm.
 */
export function Switch({ checked, onChange, label, disabled }: SwitchProps) {
  return (
    <button
      type="button"
      role="switch"
      className={styles.switch}
      aria-checked={checked}
      aria-label={label}
      disabled={disabled}
      onClick={() => onChange(!checked)}
    />
  )
}

export interface CheckboxProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type'> {
  label: ReactNode
  ref?: Ref<HTMLInputElement>
}

export function Checkbox({ label, className, ...rest }: CheckboxProps) {
  return (
    <label className={cx(styles.check, className)}>
      <input type="checkbox" {...rest} />
      {label}
    </label>
  )
}
