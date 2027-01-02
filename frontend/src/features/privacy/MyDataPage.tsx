/** Verilerim — /verilerim (#178). The member's own data: download and erasure request. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError } from '../../shared/api/client'
import { formatDateTime } from '../../shared/format'
import { Badge } from '../../shared/ui/Badge'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Field, Textarea } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { Page } from '../../shared/ui/Page'
import { ErrorState, Skeleton } from '../../shared/ui/States'
import { useToast } from '../../shared/ui/toast-context'
import memberStyles from '../members/MemberPanel.module.css'
import { MY_PHOTO } from '../members/api'
import { PhotoEditor } from '../members/MemberPhoto'
import { saveFile } from '../reports/api'
import { privacyApi, privacyKeys, type MyData } from './api'
import { erasureStatusLabel, erasureStatusTone } from './erasure-labels'
import styles from './Privacy.module.css'

export function MyDataPage() {
  const toast = useToast()
  const [asking, setAsking] = useState(false)
  const mine = useQuery({
    queryKey: privacyKeys.myData,
    queryFn: ({ signal }) => privacyApi.myData(signal),
  })
  const download = useMutation({
    mutationFn: privacyApi.exportMyData,
    onSuccess: saveFile,
    onError: (error) =>
      toast.show(error instanceof ApiError ? error.message : 'Dosya indirilemedi.', 'error'),
  })

  let body
  if (mine.isPending) {
    body = (
      <Card padded>
        <Skeleton lines={5} label="Verileriniz yükleniyor" />
      </Card>
    )
  } else if (mine.isError) {
    body = (
      <Card>
        <ErrorState onRetry={() => void mine.refetch()}>
          {mine.error instanceof ApiError ? mine.error.message : undefined}
        </ErrorState>
      </Card>
    )
  } else {
    const data = mine.data
    body = (
      <>
        <Card title="Bilgilerim" padded>
          <dl className={memberStyles.facts}>
            <Fact label="Ad soyad" value={data.full_name} />
            <Fact label="E-posta" value={data.email} />
            <Fact label="Telefon" value={data.phone ?? 'Kayıtlı değil'} />
            <Fact label="Kayıt tarihi" value={formatDateTime(data.created_at)} />
            <Fact
              label="Aydınlatma Metni"
              value={
                data.privacy_notice_at
                  ? `Sürüm ${data.privacy_notice_version}, ${formatDateTime(data.privacy_notice_at)}`
                  : 'Okunmadı'
              }
            />
          </dl>
          <p className={styles.hint}>
            Adınız veya telefonunuz yanlışsa tesis personelinden düzeltmesini isteyin.
          </p>
        </Card>
        <Card title="Fotoğrafım" padded>
          <p className={styles.hint}>
            İsteğe bağlıdır. Yalnızca girişte kimliğinizi gözle kontrol etmek için kullanılır;
            Yönetici ve Teknik Personel görür. İstediğiniz zaman kaldırabilirsiniz.
          </p>
          <PhotoEditor
            path={MY_PHOTO}
            name={data.full_name}
            consent="Fotoğrafımın girişte kimlik kontrolü için kullanılmasına onay veriyorum"
          />
        </Card>
        <Card title="Verilerimi indir" padded>
          <p className={styles.hint}>
            Dosyada iletişim bilgileriniz, fotoğrafınız, randevularınız, girişleriniz,
            abonelikleriniz, ödemeleriniz, zimmetleriniz ve bildirimleriniz bulunur.
          </p>
          <div className={styles.actions}>
            {(['pdf', 'json'] as const).map((format) => (
              <Button
                key={format}
                variant="secondary"
                disabled={download.isPending}
                busy={download.isPending && download.variables === format}
                busyText="Hazırlanıyor…"
                onClick={() => download.mutate(format)}
              >
                {format.toUpperCase()} indir
              </Button>
            ))}
          </div>
        </Card>
        <ErasureCard data={data} onAsk={() => setAsking(true)} />
        {asking ? (
          <ErasureDialog openAssignments={data.open_assignments} onClose={() => setAsking(false)} />
        ) : null}
      </>
    )
  }
  return (
    <Page title="Verilerim" breadcrumb={[{ label: 'Verilerim' }]}>
      {body}
    </Page>
  )
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </div>
  )
}

function ErasureCard({ data, onAsk }: { data: MyData; onAsk: () => void }) {
  const request = data.erasure_request
  return (
    <Card
      title="Verilerimin silinmesi"
      action={
        request ? (
          <Badge tone={erasureStatusTone[request.status]}>
            {erasureStatusLabel[request.status]}
          </Badge>
        ) : undefined
      }
      padded
    >
      {request?.status === 'BEKLIYOR' ? (
        <p>
          Talebiniz {formatDateTime(request.created_at)} tarihinde alındı. Yönetici inceledikten
          sonra bildirim alacaksınız.
        </p>
      ) : (
        <>
          {request?.status === 'REDDEDILDI' ? (
            <InlineAlert tone="warning" role="status" title="Son talebiniz reddedildi. ">
              {request.decision_reason}
            </InlineAlert>
          ) : null}
          <p className={styles.hint}>
            Talebiniz onaylanırsa adınız, telefonunuz, e-postanız ve fotoğrafınız silinir, hesabınız
            kapanır.
          </p>
          <div className={styles.actions}>
            <Button variant="danger" onClick={onAsk}>
              Verilerimin silinmesini talep et
            </Button>
          </div>
        </>
      )}
    </Card>
  )
}

function ErasureDialog({
  openAssignments,
  onClose,
}: {
  openAssignments: number
  onClose: () => void
}) {
  const toast = useToast()
  const queryClient = useQueryClient()
  const [reason, setReason] = useState('')
  const send = useMutation({
    mutationFn: () => privacyApi.requestErasure(reason.trim()),
    onSuccess: (saved) => {
      queryClient.setQueryData(privacyKeys.myData, saved)
      toast.show('Silme talebiniz alındı.')
      onClose()
    },
  })
  return (
    <Modal
      open
      onClose={send.isPending ? () => undefined : onClose}
      title="Verilerinizin silinmesini talep ediyor musunuz?"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={send.isPending}>
            Vazgeç
          </Button>
          <Button
            variant="danger"
            onClick={() => send.mutate()}
            busy={send.isPending}
            busyText="Gönderiliyor…"
          >
            Talebi Gönder
          </Button>
        </>
      }
    >
      <div className={styles.form}>
        {send.isError ? (
          <InlineAlert tone="danger" title="Talep gönderilemedi. ">
            {send.error instanceof ApiError ? send.error.message : 'Tekrar deneyin.'}
          </InlineAlert>
        ) : null}
        {openAssignments > 0 ? (
          <InlineAlert tone="warning" title="Üzerinizde açık zimmet var. ">
            İade edilmeden talep onaylanamaz.
          </InlineAlert>
        ) : null}
        <p>Yönetici onayladığında:</p>
        <ul className={styles.list}>
          <li>Adınız, telefonunuz, e-postanız ve fotoğrafınız silinir; hesabınıza giremezsiniz.</li>
          <li>Açık abonelikleriniz kapanır, gelecek randevularınız iptal edilir.</li>
          <li>Geçmiş randevu ve ödeme kayıtları anonim adla kalır.</li>
        </ul>
        <p>Bu işlem geri alınamaz. Önce verilerinizi indirmenizi öneririz.</p>
        <Field label="Gerekçe (isteğe bağlı)">
          <Textarea
            rows={3}
            maxLength={500}
            value={reason}
            onChange={(event) => setReason(event.target.value)}
          />
        </Field>
      </div>
    </Modal>
  )
}
