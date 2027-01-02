/** The plan cards (#175): the responsive grid, the face of a card and the picker of the forms. */
import type { ReactNode } from 'react'
import { useId } from 'react'
import { formatMoney } from '../../shared/format'
import type { Plan } from './plan-api'
import styles from './PlanCards.module.css'

export function PlanGrid({ children }: { children: ReactNode }) {
  return <div className={styles.grid}>{children}</div>
}

/** "8 saat · 1 ay" */
function terms(plan: Plan): string {
  const length = plan.duration_kind === 'AYLIK' ? '1 ay' : 'Tarihler seçilir'
  if (plan.subscription_type === 'PAKET') return `${plan.package_hours} saat · ${length}`
  return plan.subscription_type === 'SABIT_SAAT' ? `Haftada 1 saat · ${length}` : length
}

export function PlanFace({ plan }: { plan: Plan }) {
  return (
    <span className={styles.face}>
      <span className={styles.name}>{plan.name}</span>
      <span className={styles.price}>
        {formatMoney(plan.price)}
        {plan.duration_kind === 'SECILEN_TARIH' ? <small> / ay</small> : null}
      </span>
      <span className={styles.terms}>{terms(plan)}</span>
      {plan.description ? <span className={styles.description}>{plan.description}</span> : null}
    </span>
  )
}

export interface PlanPickerProps {
  plans: readonly Plan[]
  value: number | null
  onChange: (plan: Plan) => void
  error?: string
}

/** One card per plan as a native radio group: arrow keys move, the chosen card has a mark. */
export function PlanPicker({ plans, value, onChange, error }: PlanPickerProps) {
  const name = useId()
  return (
    <fieldset className={styles.picker} aria-describedby={error ? `${name}-error` : undefined}>
      <legend>Abonelik planı</legend>
      <PlanGrid>
        {plans.map((plan) => (
          <label key={plan.plan_id} className={styles.option}>
            <input
              type="radio"
              name={name}
              checked={plan.plan_id === value}
              aria-invalid={error ? true : undefined}
              onChange={() => onChange(plan)}
            />
            <PlanFace plan={plan} />
          </label>
        ))}
      </PlanGrid>
      {error ? (
        <span id={`${name}-error`} className={styles.error}>
          {error}
        </span>
      ) : null}
    </fieldset>
  )
}
