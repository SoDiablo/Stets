/** Ekipman Talepleri — /ekipman-talepleri (P3-H3, #123). Depo Sorumlusu and Yönetici.
 * Only Depo approves: for a Yönetici the server sends can_approve = false. */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useId, useState, type FormEvent } from 'react'
import { ApiError } from '../../shared/api/client'
import { equipmentRequestStatusLabel, type EquipmentRequestStatus } from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Field, Select, Textarea } from '../../shared/ui/Field'
import { BoxIcon } from '../../shared/ui/icons'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Modal } from '../../shared/ui/Modal'
import { NumberField } from '../../shared/ui/NumberField'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import { CellText, Pagination, Table, type Column } from '../../shared/ui/Table'
import { useToast } from '../../shared/ui/toast-context'
import type { Tone } from '../../shared/ui/tone'
import { Toolbar } from '../../shared/ui/Toolbar'
import { equipmentRequestsApi, PAGE_SIZE, reservationKeys, type EquipmentRequestRow } from './api'
import { slotText } from './dates'
import { EquipmentLimits } from './EquipmentLimits'
import styles from './Reservations.module.css'

const STATUS_TONE: Record<EquipmentRequestStatus, Tone> = {
  BEKLIYOR: 'warning',
  ATANDI: 'success',
  REDDEDILDI: 'danger',
  IPTAL: 'neutral',
}

const COLUMNS: Column<EquipmentRequestRow>[] = [
  {
    key: 'time',
    header: 'Randevu',
    render: (item) => <CellText main={slotText(item)} sub={item.facility_name} />,
  },
  { key: 'member', header: 'Üye', render: (item) => item.member_name },
  {
    key: 'equipment',
    header: 'Ekipman',
    render: (item) => (
      <CellText
        main={`${item.approved_qty ?? item.requested_qty} × ${item.equipment_name}`}
        sub={item.approved_qty ? `İstenen: ${item.requested_qty}` : undefined}
      />
    ),
  },
  { key: 'note', header: 'Not', render: (item) => item.note ?? '—' },
  {
    key: 'status',
    header: 'Durum',
    render: (item) => (
      <Badge tone={STATUS_TONE[item.status]}>{equipmentRequestStatusLabel[item.status]}</Badge>
    ),
  },
]

export function EquipmentRequestsPage() {
  const [openOnly, setOpenOnly] = useState(true)
  const [page, setPage] = useState(1)
  const [reviewing, setReviewing] = useState<EquipmentRequestRow | null>(null)
  const list = useQuery({
    queryKey: reservationKeys.equipmentRequests(openOnly, page),
    queryFn: ({ signal }) => equipmentRequestsApi.list(openOnly, page, signal),
    placeholderData: keepPreviousData,
  })
  const columns: Column<EquipmentRequestRow>[] = [
    ...COLUMNS,
    {
      key: 'actions',
      header: 'İşlemler',
      align: 'actions',
      render: (item) =>
        item.can_approve || item.can_reject ? (
          <Button
            variant="ghost"
            aria-label={`${item.member_name}, ${item.equipment_name}: incele`}
            onClick={() => setReviewing(item)}
          >
            İncele
          </Button>
        ) : null,
    },
  ]

  let body
  if (list.isPending) {
    body = <Skeleton lines={5} label="Ekipman talepleri yükleniyor" />
  } else if (list.isError) {
    body = (
      <ErrorState onRetry={() => void list.refetch()}>
        {list.error instanceof ApiError ? list.error.message : undefined}
      </ErrorState>
    )
  } else if (list.data.items.length === 0) {
    body = (
      <EmptyState
        icon={<BoxIcon />}
        title={openOnly ? 'İnceleme bekleyen talep yok' : 'Ekipman talebi yok'}
      >
        {openOnly
          ? 'Depo kararı bekleyen talepler burada görünür. Atanmış ve notu olan talepler için “Tüm talepler”i seçin.'
          : 'Üyelerin ekipman talepleri burada görünür.'}
      </EmptyState>
    )
  } else {
    body = (
      <div aria-busy={list.isPlaceholderData || undefined} className={styles.results}>
        <Table
          columns={columns}
          rows={list.data.items}
          rowKey={(item) => item.request_id}
          caption="Ekipman talepleri"
        />
        <Pagination
          total={list.data.total}
          page={list.data.page}
          pageSize={PAGE_SIZE}
          ofNoun="talepten"
          onPageChange={setPage}
        />
      </div>
    )
  }

  return (
    <Page title="Ekipman Talepleri" breadcrumb={[{ label: 'Ekipman Talepleri' }]}>
      <Card>
        <Toolbar>
          <Select
            aria-label="Talepler"
            value={openOnly ? 'acik' : 'tumu'}
            onChange={(event) => {
              setOpenOnly(event.target.value === 'acik')
              setPage(1)
            }}
          >
            <option value="acik">İnceleme bekleyenler</option>
            <option value="tumu">Tüm talepler</option>
          </Select>
        </Toolbar>
        {body}
      </Card>
      <EquipmentLimits />
      {reviewing ? <ReviewModal item={reviewing} onClose={() => setReviewing(null)} /> : null}
    </Page>
  )
}

const MIN_REASON = 5

function ReviewModal({ item, onClose }: { item: EquipmentRequestRow; onClose: () => void }) {
  const formId = useId()
  const toast = useToast()
  const queryClient = useQueryClient()
  const most = Math.min(item.max_qty, item.available_qty)
  const [rejecting, setRejecting] = useState(!item.can_approve)
  const [quantity, setQuantity] = useState(
    String(Math.min(item.approved_qty ?? item.requested_qty, most)),
  )
  const [reason, setReason] = useState('')
  const [reasonError, setReasonError] = useState<string>()
  const decide = useMutation({
    mutationFn: () =>
      rejecting
        ? equipmentRequestsApi.reject(item.request_id, reason.trim())
        : equipmentRequestsApi.approve(item.request_id, Number(quantity)),
    onSuccess: () => {
      toast.show(rejecting ? 'Talep reddedildi.' : 'Talep onaylandı, ekipman üyeye zimmetlendi.')
      onClose()
    },
    onSettled: () => void queryClient.invalidateQueries({ queryKey: reservationKeys.all }),
  })
  const submit = (event: FormEvent) => {
    event.preventDefault()
    const tooShort = rejecting && reason.trim().length < MIN_REASON
    setReasonError(tooShort ? 'Gerekçe en az 5 karakter olmalıdır.' : undefined)
    if (!tooShort) decide.mutate()
  }

  return (
    <Modal
      open
      onClose={decide.isPending ? () => undefined : onClose}
      title={rejecting ? 'Talep reddedilsin mi?' : 'Ekipman talebini incele'}
      footer={
        <>
          <Button variant="secondary" disabled={decide.isPending} onClick={onClose}>
            Vazgeç
          </Button>
          {item.can_approve && item.can_reject ? (
            <Button
              variant="ghost"
              disabled={decide.isPending}
              onClick={() => {
                decide.reset()
                setRejecting(!rejecting)
              }}
            >
              {rejecting ? 'Onaya Dön' : 'Reddet'}
            </Button>
          ) : null}
          <Button
            type="submit"
            form={formId}
            variant={rejecting ? 'danger' : 'primary'}
            busy={decide.isPending}
            busyText="Kaydediliyor…"
            disabled={!rejecting && most < 1}
          >
            {rejecting ? 'Talebi Reddet' : 'Talebi Onayla'}
          </Button>
        </>
      }
    >
      <form id={formId} className={styles.form} noValidate onSubmit={submit}>
        {decide.error ? (
          <InlineAlert tone="danger" title="İşlem tamamlanamadı. ">
            {decide.error instanceof ApiError
              ? (Object.values(decide.error.fieldErrors)[0] ?? decide.error.message)
              : 'Beklenmeyen bir hata oluştu.'}
          </InlineAlert>
        ) : null}
        <p className={styles.summary}>
          <strong>
            {item.member_name}: {item.requested_qty} × {item.equipment_name}
          </strong>
          <span>
            {item.facility_name}, {slotText(item)}
          </span>
          {item.note ? <span>Not: {item.note}</span> : null}
        </p>
        {rejecting ? (
          <Field label="Gerekçe" hint="Üyeye bildirimde gösterilir." error={reasonError}>
            <Textarea
              rows={3}
              maxLength={180}
              value={reason}
              onChange={(event) => setReason(event.target.value)}
            />
          </Field>
        ) : most < 1 ? (
          <InlineAlert tone="warning" title="Stokta ürün yok. ">
            Stok girişi yapıldıktan sonra onaylayabilir veya talebi reddedebilirsiniz.
          </InlineAlert>
        ) : (
          <NumberField
            label="Adet"
            value={quantity}
            onChange={setQuantity}
            min={1}
            max={most}
            hint={`En fazla: ${most} (azami ${item.max_qty}, kullanılabilir stok ${item.available_qty})`}
          />
        )}
      </form>
    </Modal>
  )
}
