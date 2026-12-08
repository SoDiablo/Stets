import { createContext, useContext } from 'react'

export interface FieldContextValue {
  id: string
  describedBy: string | undefined
  invalid: boolean
}

export const FieldContext = createContext<FieldContextValue | null>(null)

/** Props a control inside <Field> receives automatically (id, aria-invalid, aria-describedby). */
export function useFieldControl(own: {
  id?: string
  'aria-describedby'?: string
  'aria-invalid'?: unknown
}) {
  const field = useContext(FieldContext)
  if (!field) {
    return {}
  }
  const describedBy =
    [field.describedBy, own['aria-describedby']].filter(Boolean).join(' ') || undefined
  return {
    id: own.id ?? field.id,
    'aria-describedby': describedBy,
    'aria-invalid': field.invalid ? (true as const) : undefined,
  }
}
