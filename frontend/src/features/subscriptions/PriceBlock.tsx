/** A price for one member (#175): the plan's price, a discount, or a special price. Controlled. */
import type { ReactNode } from 'react'
import { Field, Input } from '../../shared/ui/Field'
import { Money } from '../../shared/ui/Money'
import { customError, discountError, previewPrice, type PriceRule } from './money'
import styles from './Subscriptions.module.css'

export interface PriceBlockProps {
  title: string
  /** "Plan fiyatı, indirimsiz": what applies while both fields are empty. */
  hint?: ReactNode
  /** null: an old subscription without a plan; only a special price is possible. */
  listPrice: string | null
  listLabel: string
  value: PriceRule
  onChange: (next: PriceRule) => void
}

export function PriceBlock({
  title,
  hint,
  listPrice,
  listLabel,
  value,
  onChange,
}: PriceBlockProps) {
  const price =
    listPrice === null && value.custom === '' ? null : previewPrice(listPrice ?? '0', value)
  return (
    <fieldset className={styles.price}>
      <legend>{title}</legend>
      {hint ? <p className={styles.muted}>{hint}</p> : null}
      {/* Typing in one clears the other: only one of the two can apply. */}
      <div className={styles.pair}>
        {listPrice !== null ? (
          <Field label="İndirim (%)" error={discountError(value)}>
            <Input
              inputMode="decimal"
              autoComplete="off"
              placeholder="ör. 10"
              value={value.discount}
              onChange={(event) => onChange({ discount: event.target.value, custom: '' })}
            />
          </Field>
        ) : null}
        <Field label="Bu üyeye özel fiyat (TL)" error={customError(value)}>
          <Input
            inputMode="decimal"
            autoComplete="off"
            placeholder="ör. 900"
            value={value.custom}
            onChange={(event) => onChange({ discount: '', custom: event.target.value })}
          />
        </Field>
      </div>
      <p className={styles.total}>
        {listPrice !== null ? (
          <span>
            {listLabel}: <Money value={listPrice} />
          </span>
        ) : null}
        <strong aria-live="polite">
          Ödenecek: {price === null ? '—' : <Money value={price} />}
        </strong>
      </p>
    </fieldset>
  )
}
