/** Ayarlar → "KVKK Bilgileri" (#178): who is responsible for the data. Yönetici only. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { ApiError } from '../../shared/api/client'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Field, Input, Textarea } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { ErrorState, Skeleton } from '../../shared/ui/States'
import { useToast } from '../../shared/ui/toast-context'
import { noticeQuery, privacyApi, privacyKeys, type ControllerBody } from './api'
import styles from './Privacy.module.css'

export function ControllerCard() {
  const notice = useQuery(noticeQuery)
  return (
    <Card title="KVKK Bilgileri" padded>
      {notice.data ? (
        <ControllerForm initial={notice.data} />
      ) : notice.isError ? (
        <ErrorState onRetry={() => void notice.refetch()} />
      ) : (
        <Skeleton lines={4} label="KVKK bilgileri yükleniyor" />
      )}
    </Card>
  )
}

function ControllerForm({ initial }: { initial: ControllerBody }) {
  const toast = useToast()
  const queryClient = useQueryClient()
  const [values, setValues] = useState<ControllerBody>({
    controller_name: initial.controller_name,
    controller_address: initial.controller_address,
    controller_email: initial.controller_email,
  })
  const save = useMutation({
    mutationFn: privacyApi.updateController,
    onSuccess: (saved) => {
      queryClient.setQueryData(privacyKeys.notice, saved)
      toast.show('KVKK bilgileri kaydedildi.')
    },
  })
  const failure = save.error
  const errors = failure instanceof ApiError ? failure.fieldErrors : {}
  const field = (name: keyof ControllerBody) => ({
    value: values[name],
    required: true,
    onChange: (event: { target: { value: string } }) =>
      setValues((current) => ({ ...current, [name]: event.target.value })),
  })
  return (
    <form
      className={styles.form}
      onSubmit={(event: FormEvent) => {
        event.preventDefault()
        save.mutate(values)
      }}
    >
      <p className={styles.hint}>
        Aydınlatma Metni ve Gizlilik Politikası’nda veri sorumlusu olarak görünür.
      </p>
      <Field label="Tesis / kurum adı" error={errors.controller_name}>
        <Input maxLength={150} {...field('controller_name')} />
      </Field>
      <Field label="Adres" error={errors.controller_address}>
        <Textarea rows={2} maxLength={300} {...field('controller_address')} />
      </Field>
      <Field label="E-posta" error={errors.controller_email}>
        <Input type="email" maxLength={190} {...field('controller_email')} />
      </Field>
      {failure && Object.keys(errors).length === 0 ? (
        <InlineAlert tone="danger" title="Kaydedilemedi. ">
          {failure instanceof ApiError ? failure.message : 'Tekrar deneyin.'}
        </InlineAlert>
      ) : null}
      <div className={styles.actions}>
        <Button type="submit" busy={save.isPending} busyText="Kaydediliyor…">
          Kaydet
        </Button>
      </div>
    </form>
  )
}
