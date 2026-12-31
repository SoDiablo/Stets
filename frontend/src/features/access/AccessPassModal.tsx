/** Staff access QR for a member without a phone (P3-K4): created once, then shown or printed. */
import { useMutation, useQuery } from '@tanstack/react-query'
import { useId, useState, type FormEvent } from 'react'
import { ApiError } from '../../shared/api/client'
import { formatDateTime } from '../../shared/format'
import { Button } from '../../shared/ui/Button'
import { Field, Input, Select } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { saveFile } from '../reports/api'
import { accessApi, accessKeys, type AccessPassBody } from './api'
import styles from './Access.module.css'
import { QrImage } from './QrImage'

const HOUR = 3_600_000
const MAX_USES = 10

/** Value of a datetime-local input, in the device's time zone. */
function toInput(time: number): string {
  const local = new Date(time - new Date(time).getTimezoneOffset() * 60_000)
  return local.toISOString().slice(0, 16)
}

export interface AccessPassModalProps {
  member: { user_id: number; full_name: string }
  onClose: () => void
}

export function AccessPassModal({ member, onClose }: AccessPassModalProps) {
  const formId = useId()
  const [reservationId, setReservationId] = useState('')
  const [from, setFrom] = useState(() => toInput(Date.now()))
  const [until, setUntil] = useState(() => toInput(Date.now() + 3 * HOUR))
  const [uses, setUses] = useState('2')
  const [invalid, setInvalid] = useState<string | null>(null)

  const reservations = useQuery({
    queryKey: accessKeys.reservations(member.user_id),
    queryFn: ({ signal }) => accessApi.reservations(member.user_id, signal),
  })
  const create = useMutation({ mutationFn: accessApi.createPass })
  const print = useMutation({ mutationFn: accessApi.passPdf, onSuccess: saveFile })

  const submit = (event: FormEvent) => {
    event.preventDefault()
    const body: AccessPassBody = { member_user_id: member.user_id, max_uses: Number(uses) }
    if (reservationId) {
      body.reservation_id = Number(reservationId)
    } else {
      const start = new Date(from).getTime()
      const end = new Date(until).getTime()
      const problem = !(end > start)
        ? 'Bitiş, başlangıçtan sonra olmalıdır.'
        : end - start > 24 * HOUR
          ? "Erişim QR'ı en fazla 24 saat geçerli olabilir."
          : end <= Date.now()
            ? 'Bitiş zamanı geçmişte olamaz.'
            : null
      setInvalid(problem)
      if (problem) return
      body.valid_from = new Date(start).toISOString()
      body.valid_until = new Date(end).toISOString()
    }
    create.mutate(body)
  }

  const failure = create.error ?? print.error
  const alert = failure ? (
    <InlineAlert tone="danger" title="İşlem tamamlanamadı">
      <p>{failure instanceof ApiError ? failure.message : 'Beklenmeyen bir hata oluştu.'}</p>
    </InlineAlert>
  ) : null

  if (create.data) {
    const pass = create.data
    return (
      <Modal
        open
        onClose={onClose}
        title={`Erişim QR'ı: ${pass.member_name}`}
        footer={
          <>
            <Button variant="secondary" onClick={onClose}>
              Kapat
            </Button>
            <Button disabled={print.isPending} onClick={() => print.mutate(pass.pass_id)}>
              Yazdır (PDF)
            </Button>
          </>
        }
      >
        {alert}
        <div className={styles.center}>
          <QrImage svg={pass.svg} alt={`${pass.member_name} için erişim QR'ı`} />
          <p>
            {formatDateTime(pass.valid_from)} – {formatDateTime(pass.valid_until)} · {pass.max_uses}{' '}
            okutma
          </p>
          <p>Pencere kapanınca kod tekrar gösterilmez; üyeye vermek için yazdırın.</p>
        </div>
      </Modal>
    )
  }

  return (
    <Modal
      open
      onClose={onClose}
      title={`Erişim QR'ı: ${member.full_name}`}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Vazgeç
          </Button>
          <Button type="submit" form={formId} disabled={create.isPending}>
            QR Oluştur
          </Button>
        </>
      }
    >
      {alert}
      <form id={formId} onSubmit={submit} noValidate className={styles.form}>
        <p>Telefonu veya kamerası olmayan üye bu kodu kapıdaki kameraya gösterir.</p>
        <Field label="Geçerlilik">
          <Select value={reservationId} onChange={(event) => setReservationId(event.target.value)}>
            <option value="">Zaman aralığı</option>
            {reservations.data?.map((item) => (
              <option key={item.reservation_id} value={item.reservation_id}>
                Randevu: {item.facility_name} · {formatDateTime(item.starts_at)}
              </option>
            ))}
          </Select>
        </Field>
        {reservationId ? (
          <p>Randevudan 30 dakika önce başlar, randevu bitince sona erer.</p>
        ) : (
          <>
            <Field label="Başlangıç">
              <Input
                type="datetime-local"
                value={from}
                onChange={(event) => setFrom(event.target.value)}
              />
            </Field>
            <Field label="Bitiş" error={invalid ?? undefined} hint="En fazla 24 saat.">
              <Input
                type="datetime-local"
                value={until}
                onChange={(event) => setUntil(event.target.value)}
              />
            </Field>
          </>
        )}
        <Field label="Kullanım hakkı" hint="Giriş ve çıkış ayrı sayılır.">
          <Select value={uses} onChange={(event) => setUses(event.target.value)}>
            {Array.from({ length: MAX_USES }, (_, index) => (
              <option key={index} value={index + 1}>
                {index + 1} okutma
              </option>
            ))}
          </Select>
        </Field>
      </form>
    </Modal>
  )
}
