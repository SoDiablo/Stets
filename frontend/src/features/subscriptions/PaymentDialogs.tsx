/**
 * "Ödeme Kaydet" and "Ödemeyi Düzelt" (#175). Both read the subscription first, so the amount is
 * what is left now and the method is the member's last one. A payment is never changed: a
 * correction is a second, negative entry with a reason (only Yönetici; the server checks it).
 */
import { useQuery } from '@tanstack/react-query'
import { useId, useState, type FormEvent, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { formatDate, formatDateTime, formatMoney } from '../../shared/format'
import { paymentMethodLabel, type PaymentMethod } from '../../shared/labels/tr'
import { Button } from '../../shared/ui/Button'
import { DateTimeInput, Field, Input, Select } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { ErrorState, Skeleton } from '../../shared/ui/States'
import { subscriptionKeys, subscriptionsApi } from './api'
import { planTitle } from './labels'
import { AMOUNT_ERROR, amountText, parseAmount } from './money'
import { paymentsApi, type PaymentBody } from './payment-api'
import styles from './Subscriptions.module.css'
import type { SubscriptionDetailData } from './types'
import { errorText, useSubscriptionAction } from './use-subscription-action'

const METHODS = Object.keys(paymentMethodLabel) as PaymentMethod[]
const ISTANBUL = '+03:00'

/** Now in Istanbul as the value of a DateTimeInput ("2027-01-02T19:40"). */
function nowLocal(): string {
  return new Date(Date.now() + 3 * 3_600_000).toISOString().slice(0, 16)
}

export interface PaymentDialogProps {
  subscriptionId: number
  onClose: () => void
}

/** The dialog frame; the form appears once the subscription is loaded. */
function DetailDialog({
  subscriptionId,
  title,
  onClose,
  children,
}: PaymentDialogProps & {
  title: string
  children: (item: SubscriptionDetailData) => ReactNode
}) {
  const detail = useQuery({
    queryKey: subscriptionKeys.detail(subscriptionId),
    queryFn: ({ signal }) => subscriptionsApi.get(subscriptionId, signal),
    staleTime: 0,
  })
  // Only what was read after opening: a cached amount may be old. Later refreshes of the data keep
  // the form, so nothing typed is lost.
  const ready = detail.isFetchedAfterMount ? detail.data : undefined
  // Portal: in a list the dialog would inherit the nowrap of the table cell.
  return createPortal(
    ready ? (
      children(ready)
    ) : (
      <Modal
        open
        onClose={onClose}
        title={title}
        footer={
          <Button variant="secondary" onClick={onClose}>
            Vazgeç
          </Button>
        }
      >
        {detail.isError ? (
          <ErrorState onRetry={() => void detail.refetch()}>{errorText(detail.error)}</ErrorState>
        ) : (
          <Skeleton lines={4} label="Abonelik yükleniyor" />
        )}
      </Modal>
    ),
    document.body,
  )
}

function what(item: SubscriptionDetailData): string {
  return `${item.member_name}: ${planTitle(item)}, ${formatDate(item.starts_on)} – ${formatDate(item.ends_on)}`
}

export function PaymentDialog(props: PaymentDialogProps) {
  return (
    <DetailDialog {...props} title="Ödeme Kaydet">
      {(item) => <PaymentForm item={item} onClose={props.onClose} />}
    </DetailDialog>
  )
}

function PaymentForm({ item, onClose }: { item: SubscriptionDetailData; onClose: () => void }) {
  const formId = useId()
  const [opened] = useState(nowLocal)
  const [amount, setAmount] = useState(amountText(item.remaining_amount ?? '0'))
  const [method, setMethod] = useState<PaymentMethod>(item.member_last_method ?? 'NAKIT')
  const [paidAt, setPaidAt] = useState(opened)
  const [note, setNote] = useState('')
  const [checked, setChecked] = useState(false)
  const remaining = Number(item.remaining_amount ?? 0)
  const value = parseAmount(amount)
  const amountError =
    value === null || Number(value) === 0
      ? AMOUNT_ERROR
      : Number(value) > remaining
        ? `Kalan tutardan fazla olamaz: ${formatMoney(remaining)}.`
        : undefined
  const save = useSubscriptionAction(
    (body: PaymentBody) => paymentsApi.record(item.subscription_id, body),
    `Ödeme kaydedildi: ${item.member_name}.`,
    onClose,
  )
  const submit = (event: FormEvent) => {
    event.preventDefault()
    setChecked(true)
    if (amountError || value === null || paidAt === '') return
    save.mutate({
      amount: value,
      method,
      ...(paidAt !== opened && { paid_at: `${paidAt}:00${ISTANBUL}` }),
      ...(note.trim() && { note: note.trim() }),
    })
  }
  return (
    <FormDialog
      title="Ödeme Kaydet"
      formId={formId}
      action="Ödemeyi Kaydet"
      saving={save.isPending}
      error={save.error}
      onClose={onClose}
      onSubmit={submit}
    >
      <p>
        {what(item)}. Fiyat {formatMoney(item.price ?? '0')}, ödenen {formatMoney(item.paid_total)},{' '}
        <strong>kalan {formatMoney(remaining)}</strong>.
      </p>
      <Field
        label="Tutar (TL)"
        error={checked || Number(value) > remaining ? amountError : undefined}
      >
        <Input
          inputMode="decimal"
          autoComplete="off"
          value={amount}
          onChange={(event) => setAmount(event.target.value)}
        />
      </Field>
      <Field label="Yöntem">
        <Select value={method} onChange={(event) => setMethod(event.target.value as PaymentMethod)}>
          {METHODS.map((code) => (
            <option key={code} value={code}>
              {paymentMethodLabel[code]}
            </option>
          ))}
        </Select>
      </Field>
      <Field
        label="Ödeme zamanı"
        error={checked && paidAt === '' ? 'Ödeme zamanını girin.' : undefined}
      >
        <DateTimeInput
          value={paidAt}
          max={nowLocal()}
          onChange={(event) => setPaidAt(event.target.value)}
        />
      </Field>
      <Field label="Not (isteğe bağlı)" hint="Üye bu notu görmez.">
        <Input
          autoComplete="off"
          maxLength={500}
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />
      </Field>
    </FormDialog>
  )
}

export function CorrectionDialog({
  paymentId,
  ...props
}: PaymentDialogProps & { paymentId?: number }) {
  return (
    <DetailDialog {...props} title="Ödemeyi Düzelt">
      {(item) => <CorrectionForm item={item} paymentId={paymentId} onClose={props.onClose} />}
    </DetailDialog>
  )
}

function CorrectionForm({
  item,
  paymentId,
  onClose,
}: {
  item: SubscriptionDetailData
  paymentId?: number
  onClose: () => void
}) {
  const formId = useId()
  const open = item.payments.filter((row) => Number(row.net_amount) > 0)
  const [chosen, setChosen] = useState(paymentId ?? open[0]?.payment_id ?? 0)
  const [amount, setAmount] = useState('')
  const [reason, setReason] = useState('')
  const [checked, setChecked] = useState(false)
  const net = Number(open.find((row) => row.payment_id === chosen)?.net_amount ?? 0)
  const value = parseAmount(amount)
  const amountError =
    value === null
      ? AMOUNT_ERROR
      : Number(value) >= net
        ? `${formatMoney(net)} tutarından az olmalıdır. Eksik kalan kısmı yeni ödeme olarak ekleyin.`
        : undefined
  const save = useSubscriptionAction(
    (body: { correct_amount: string; reason: string }) =>
      paymentsApi.correct(item.subscription_id, chosen, body),
    `Ödeme düzeltildi: ${item.member_name}.`,
    onClose,
  )
  const submit = (event: FormEvent) => {
    event.preventDefault()
    setChecked(true)
    if (amountError || value === null || !reason.trim()) return
    save.mutate({ correct_amount: value, reason: reason.trim() })
  }
  return (
    <FormDialog
      title="Ödemeyi Düzelt"
      formId={formId}
      action="Düzeltmeyi Kaydet"
      saving={save.isPending}
      error={save.error}
      onClose={onClose}
      onSubmit={submit}
    >
      <p>{what(item)}. Ödeme silinmez; fark, gerekçesiyle ayrı bir kayıt olarak eklenir.</p>
      <Field label="Ödeme">
        <Select value={chosen} onChange={(event) => setChosen(Number(event.target.value))}>
          {open.map((row) => (
            <option key={row.payment_id} value={row.payment_id}>
              {formatDateTime(row.paid_at)} · {formatMoney(row.net_amount ?? '0')} ·{' '}
              {paymentMethodLabel[row.method]}
            </option>
          ))}
        </Select>
      </Field>
      <Field
        label="Gerçekte alınan tutar (TL)"
        error={checked ? amountError : undefined}
        hint="Ödeme hiç alınmadıysa 0 yazın."
      >
        <Input
          inputMode="decimal"
          autoComplete="off"
          value={amount}
          onChange={(event) => setAmount(event.target.value)}
        />
      </Field>
      <Field label="Gerekçe" error={checked && !reason.trim() ? 'Gerekçe zorunludur.' : undefined}>
        <Input
          autoComplete="off"
          maxLength={500}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
        />
      </Field>
    </FormDialog>
  )
}

/** A dialog with one form, its error and its two buttons. */
export function FormDialog({
  title,
  formId,
  action,
  danger,
  saving,
  error,
  onClose,
  onSubmit,
  wide,
  children,
}: {
  title: string
  formId: string
  action: string
  danger?: boolean
  saving: boolean
  error: unknown
  onClose: () => void
  onSubmit: (event: FormEvent) => void
  wide?: boolean
  children: ReactNode
}) {
  return (
    <Modal
      open
      wide={wide}
      onClose={saving ? () => undefined : onClose}
      title={title}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={saving}>
            Vazgeç
          </Button>
          <Button
            type="submit"
            form={formId}
            variant={danger ? 'danger' : 'primary'}
            busy={saving}
            busyText="Kaydediliyor…"
          >
            {action}
          </Button>
        </>
      }
    >
      <form id={formId} className={styles.form} noValidate onSubmit={onSubmit}>
        {error ? (
          <InlineAlert tone="danger" title="Kaydedilemedi. ">
            {errorText(error)}
          </InlineAlert>
        ) : null}
        {children}
      </form>
    </Modal>
  )
}
