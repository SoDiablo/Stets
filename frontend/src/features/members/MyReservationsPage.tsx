/** Randevularım — /randevularim (P3-K2). The first page a member sees after logging in. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError } from '../../shared/api/client'
import { formatDateTime } from '../../shared/format'
import {
  equipmentRequestStatusLabel,
  reservationStatusLabel,
  reservationStatusTone,
} from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Button, LinkButton } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { PlusIcon, QrIcon } from '../../shared/ui/icons'
import { ConfirmDialog } from '../../shared/ui/Modal'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import { useToast } from '../../shared/ui/toast-context'
import { EntryHistoryCard } from '../access/EntryHistoryCard'
import styles from './MemberPanel.module.css'
import { myApi, myKeys, type EquipmentRequest, type MyReservation } from './my-api'

const BOOK_PATH = '/randevularim/yeni'

/** "05.01.2027 18:00–19:00" */
const timeRange = ({ starts_at, ends_at }: MyReservation) =>
  `${formatDateTime(starts_at)}–${formatDateTime(ends_at).slice(-5)}`

const equipmentText = (item: EquipmentRequest) =>
  `${item.approved_qty ?? item.requested_qty} × ${item.equipment_name} (${equipmentRequestStatusLabel[item.status]})`

export function MyReservationsPage() {
  const toast = useToast()
  const queryClient = useQueryClient()
  const [cancelling, setCancelling] = useState<{ item: MyReservation; free: boolean } | null>(null)
  const list = useQuery({
    queryKey: myKeys.reservations,
    queryFn: ({ signal }) => myApi.reservations(signal),
  })
  const cancel = useMutation({
    mutationFn: myApi.cancel,
    onSuccess: ({ credit_returned }) =>
      toast.show(
        credit_returned
          ? 'Randevunuz iptal edildi, saat hakkınız iade edildi.'
          : 'Randevunuz iptal edildi.',
      ),
    onError: (error) =>
      toast.show(error instanceof ApiError ? error.message : 'Randevu iptal edilemedi.', 'error'),
    onSettled: () => {
      setCancelling(null)
      return queryClient.invalidateQueries({ queryKey: ['me'] })
    },
  })

  const row = (item: MyReservation) => (
    <li key={item.reservation_id} className={styles.row}>
      <div className={styles.rowText}>
        <h3>{item.facility_name}</h3>
        <time dateTime={item.starts_at}>{timeRange(item)}</time>
        {item.status_reason ? <span>{item.status_reason}</span> : null}
        {item.equipment.length > 0 ? (
          <span>Ekipman: {item.equipment.map(equipmentText).join(', ')}</span>
        ) : null}
      </div>
      <Badge tone={reservationStatusTone[item.status]}>{reservationStatusLabel[item.status]}</Badge>
      {item.can_cancel ? (
        <Button
          variant="secondary"
          aria-label={`${item.facility_name}, ${timeRange(item)}: iptal et`}
          onClick={() =>
            setCancelling({ item, free: Date.now() < Date.parse(item.free_cancel_until) })
          }
        >
          İptal Et
        </Button>
      ) : null}
    </li>
  )

  let body
  if (list.data) {
    const { upcoming, past } = list.data
    body = (
      <>
        <Card title="Yaklaşan randevular">
          {upcoming.length > 0 ? (
            <ul className={styles.rows}>{upcoming.map(row)}</ul>
          ) : (
            <EmptyState
              level={3}
              title="Yaklaşan randevunuz yok"
              action={<LinkButton to={BOOK_PATH}>Randevu Al</LinkButton>}
            >
              Boş saatleri görüp size uygun alan ve saat için randevu alabilirsiniz.
            </EmptyState>
          )}
        </Card>
        <EntryHistoryCard />
        <Card title="Geçmiş randevular">
          {past.length > 0 ? (
            <ul className={styles.rows}>{past.map(row)}</ul>
          ) : (
            <EmptyState level={3} title="Geçmiş randevunuz yok">
              Tamamlanan, iptal edilen ve ertelenen randevularınız burada listelenir.
            </EmptyState>
          )}
        </Card>
      </>
    )
  } else if (list.isError) {
    body = (
      <Card>
        <ErrorState title="Randevular yüklenemedi" onRetry={() => void list.refetch()}>
          {list.error instanceof ApiError ? list.error.message : undefined}
        </ErrorState>
      </Card>
    )
  } else {
    body = (
      <Card>
        <Skeleton lines={5} label="Randevular yükleniyor" />
      </Card>
    )
  }

  return (
    <Page
      title="Randevularım"
      breadcrumb={[{ label: 'Randevularım' }]}
      actions={
        <LinkButton to={BOOK_PATH} icon={<PlusIcon />}>
          Randevu Al
        </LinkButton>
      }
    >
      <nav className={styles.quick} aria-label="QR ile giriş">
        <LinkButton variant="secondary" to="/qr-okut" icon={<QrIcon />}>
          QR Okut
        </LinkButton>
        <LinkButton variant="secondary" to="/qr-olustur" icon={<QrIcon />}>
          QR Oluştur
        </LinkButton>
      </nav>
      {body}
      {cancelling ? (
        <ConfirmDialog
          open
          title="Randevu iptal edilsin mi?"
          confirmLabel="Randevuyu İptal Et"
          tone="danger"
          busy={cancel.isPending}
          onConfirm={() => cancel.mutate(cancelling.item.reservation_id)}
          onCancel={() => setCancelling(null)}
        >
          {cancelling.item.facility_name}, {timeRange(cancelling.item)}.{' '}
          {cancelling.free
            ? 'Başlangıca 6 saatten fazla var: bu randevu için saat hakkı kullanıldıysa iade edilir.'
            : 'Başlangıca 6 saatten az kaldı: bu randevu için kullanılan saat hakkı iade edilmez.'}
        </ConfirmDialog>
      ) : null}
    </Page>
  )
}
