/**
 * "Aboneliği düzenle" (#175), behind the pen of Abonelik Ayrıntısı: the price of this period and of
 * the next one. The payment buttons and the early closing open their own dialogs.
 */
import { useId, useState } from 'react'
import { Button } from '../../shared/ui/Button'
import { Field, Input } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { manageApi, type PriceUpdateBody } from './manage-api'
import { customError, discountError, ruleOf, ruleValues, type PriceRule } from './money'
import { FormDialog } from './PaymentDialogs'
import { PriceBlock } from './PriceBlock'
import styles from './Subscriptions.module.css'
import type { SubscriptionDetailData } from './types'
import { useSubscriptionAction } from './use-subscription-action'

export interface EditSubscriptionModalProps {
  item: SubscriptionDetailData
  onClose: () => void
  /** Undefined: not possible now (paid, nothing to correct) or not for this role. */
  onPay?: () => void
  onCorrect?: () => void
  onEnd?: () => void
}

const same = (a: PriceRule, b: PriceRule) => a.discount === b.discount && a.custom === b.custom
const invalid = (rule: PriceRule) => Boolean(discountError(rule) ?? customError(rule))

export function EditSubscriptionModal({
  item,
  onClose,
  onPay,
  onCorrect,
  onEnd,
}: EditSubscriptionModalProps) {
  const formId = useId()
  const [savedNow] = useState(() => ruleOf(item.discount_percent, item.custom_price))
  const [savedNext] = useState(() => ruleOf(item.renewal_discount_percent, item.renewal_price))
  const [now, setNow] = useState(savedNow)
  const [next, setNext] = useState(savedNext)
  const [reason, setReason] = useState('')
  const renewable = item.status === 'AKTIF' && !item.renewal_requested
  const save = useSubscriptionAction(
    (body: PriceUpdateBody) => manageApi.updatePrice(item.subscription_id, body),
    `Fiyat güncellendi: ${item.member_name}.`,
    onClose,
  )
  return (
    <FormDialog
      wide
      title="Aboneliği Düzenle"
      formId={formId}
      action="Fiyatı Kaydet"
      saving={save.isPending}
      error={save.error}
      onClose={onClose}
      onSubmit={(event) => {
        event.preventDefault()
        if (invalid(now) || invalid(next)) return
        const body: PriceUpdateBody = {}
        if (!same(now, savedNow)) {
          const { discount, custom } = ruleValues(now)
          Object.assign(body, { discount_percent: discount, custom_price: custom })
        }
        if (!same(next, savedNext)) {
          const { discount, custom } = ruleValues(next)
          Object.assign(body, { renewal_discount_percent: discount, renewal_price: custom })
        }
        if (Object.keys(body).length === 0) onClose()
        else save.mutate({ ...body, ...(reason.trim() && { price_reason: reason.trim() }) })
      }}
    >
      <PriceBlock
        title="Bu dönemin fiyatı"
        hint="Son fiyat, alınan ödemeden az olamaz. Planın fiyatı değişmez."
        listPrice={item.list_price}
        listLabel="Liste fiyatı"
        value={now}
        onChange={setNow}
      />
      {renewable ? (
        <PriceBlock
          title="Yenileme fiyatı (sonraki dönem)"
          hint="Boş bırakılırsa: plan fiyatı, indirimsiz. Girilen indirim yalnızca bir kez kullanılır."
          listPrice={item.next_period.list_price}
          listLabel="Planın bugünkü fiyatı"
          value={next}
          onChange={setNext}
        />
      ) : item.renewal_requested ? (
        <InlineAlert tone="info">
          Yeni dönem açıldı; fiyatını yeni abonelikten düzenleyin.
        </InlineAlert>
      ) : null}
      <Field label="Gerekçe (isteğe bağlı)" hint="Denetim kaydına yazılır; üye görmez.">
        <Input
          autoComplete="off"
          maxLength={500}
          value={reason}
          onChange={(event) => setReason(event.target.value)}
        />
      </Field>
      {onPay || onCorrect || onEnd ? (
        <div className={styles.actionRow}>
          {onPay ? (
            <Button variant="secondary" onClick={onPay}>
              Ödeme Kaydet
            </Button>
          ) : null}
          {onCorrect ? (
            <Button variant="secondary" onClick={onCorrect}>
              Ödemeyi Düzelt
            </Button>
          ) : null}
          {onEnd ? (
            <Button variant="danger" onClick={onEnd}>
              Aboneliği Sonlandır
            </Button>
          ) : null}
        </div>
      ) : null}
    </FormDialog>
  )
}

/** Early closing: Yönetici only, a reason is required, it cannot be undone. */
export function EndSubscriptionDialog({
  item,
  onClose,
}: {
  item: SubscriptionDetailData
  onClose: () => void
}) {
  const formId = useId()
  const [reason, setReason] = useState('')
  const [checked, setChecked] = useState(false)
  const end = useSubscriptionAction(
    (text: string) => manageApi.close(item.subscription_id, text),
    `Abonelik sonlandırıldı: ${item.member_name}.`,
    onClose,
  )
  return (
    <FormDialog
      title="Abonelik sonlandırılsın mı?"
      formId={formId}
      action="Aboneliği Sonlandır"
      danger
      saving={end.isPending}
      error={end.error}
      onClose={onClose}
      onSubmit={(event) => {
        event.preventDefault()
        setChecked(true)
        if (reason.trim()) end.mutate(reason.trim())
      }}
    >
      <p>
        {item.member_name} aboneliği hemen kapanır ve geri açılamaz.
        {item.subscription_type === 'SABIT_SAAT'
          ? ' Başlamamış sabit saat randevuları serbest kalır.'
          : ''}{' '}
        Ödemeler ve geçmiş silinmez.
      </p>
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
