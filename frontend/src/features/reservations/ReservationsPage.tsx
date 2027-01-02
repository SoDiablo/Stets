/** Randevular — /randevular (P3-H1, #121). Yönetici and Teknik Personel. */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { ApiError } from '../../shared/api/client'
import {
  reservationStatusLabel,
  reservationStatusTone,
  type ReservationStatus,
} from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Button, LinkButton } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Checkbox, DateInput, Select } from '../../shared/ui/Field'
import { CalendarIcon, PlusIcon } from '../../shared/ui/icons'
import { ConfirmDialog } from '../../shared/ui/Modal'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import { CellText, Pagination, Table, type Column } from '../../shared/ui/Table'
import { useToast } from '../../shared/ui/toast-context'
import { Toolbar } from '../../shared/ui/Toolbar'
import { facilitiesApi, facilityKeys, type FacilityFilters } from '../facilities/api'
import {
  PAGE_SIZE,
  reservationKeys,
  reservationsApi,
  type Reservation,
  type ReservationFilters,
} from './api'
import { slotText } from './dates'
import { todayIso } from '../maintenance/record-schema'
import styles from './Reservations.module.css'

type Status = ReservationFilters['status']
const VALID = 'GECERLI'
const STATUSES = Object.keys(reservationStatusLabel) as ReservationStatus[]
/** Also areas that are closed now: they can have reservations. */
const SPORT_AREAS: FacilityFilters = {
  q: '',
  status: '',
  availableOnly: false,
  page: 1,
  areaGroup: 'SPOR',
}

const COLUMNS: Column<Reservation>[] = [
  { key: 'time', header: 'Tarih ve Saat', render: (item) => slotText(item) },
  { key: 'area', header: 'Alan', render: (item) => item.facility_name },
  {
    key: 'member',
    header: 'Üye',
    render: (item) => (
      <CellText main={item.member_name} sub={item.is_fixed_hour ? 'Sabit saat' : undefined} />
    ),
  },
  { key: 'creator', header: 'Oluşturan', render: (item) => item.created_by_name },
  {
    key: 'status',
    header: 'Durum',
    render: (item) => (
      <CellText
        main={
          <Badge tone={reservationStatusTone[item.status]}>
            {reservationStatusLabel[item.status]}
          </Badge>
        }
        sub={item.status_reason ?? undefined}
      />
    ),
  },
]

export function ReservationsPage() {
  const toast = useToast()
  const queryClient = useQueryClient()
  const [cancelling, setCancelling] = useState<Reservation | null>(null)
  // From the dashboard: ?durum=GECERLI (today's) and ?durum=ERTELENDI&sonrasi=1 (postponed).
  const [params] = useSearchParams()
  const [filters, setFilters] = useState<ReservationFilters>(() => {
    const wanted = params.get('durum') ?? ''
    return {
      day: todayIso(),
      andLater: params.get('sonrasi') === '1',
      facilityId: '',
      status: wanted === VALID || wanted in reservationStatusLabel ? (wanted as Status) : '',
      page: 1,
    }
  })
  const change = (next: Partial<ReservationFilters>) =>
    setFilters((current) => ({ ...current, page: 1, ...next }))
  const areas = useQuery({
    queryKey: facilityKeys.list(SPORT_AREAS),
    queryFn: ({ signal }) => facilitiesApi.list(SPORT_AREAS, signal, 100),
  })
  const list = useQuery({
    queryKey: reservationKeys.list(filters),
    queryFn: ({ signal }) => reservationsApi.list(filters, signal),
    placeholderData: keepPreviousData,
  })
  const cancel = useMutation({
    mutationFn: reservationsApi.cancel,
    onSuccess: ({ credit_returned }) =>
      toast.show(
        credit_returned
          ? 'Randevu iptal edildi, üyenin saat hakkı iade edildi.'
          : 'Randevu iptal edildi.',
      ),
    onError: (error) =>
      toast.show(error instanceof ApiError ? error.message : 'Randevu iptal edilemedi.', 'error'),
    onSettled: () => {
      setCancelling(null)
      return queryClient.invalidateQueries({ queryKey: reservationKeys.all })
    },
  })
  const columns: Column<Reservation>[] = [
    ...COLUMNS,
    {
      key: 'actions',
      header: 'İşlemler',
      align: 'actions',
      render: (item) =>
        item.can_cancel ? (
          <Button
            variant="ghost"
            aria-label={`${item.member_name}, ${slotText(item)}: iptal et`}
            onClick={() => setCancelling(item)}
          >
            İptal Et
          </Button>
        ) : null,
    },
  ]

  let body
  if (list.isPending) {
    body = <Skeleton lines={6} label="Randevular yükleniyor" />
  } else if (list.isError) {
    body = (
      <ErrorState onRetry={() => void list.refetch()}>
        {list.error instanceof ApiError ? list.error.message : undefined}
      </ErrorState>
    )
  } else if (list.data.items.length === 0) {
    body = (
      <EmptyState icon={<CalendarIcon />} title="Randevu bulunamadı">
        Seçilen gün ve filtrelere uyan randevu yok. Tüm günleri görmek için tarihi temizleyin.
      </EmptyState>
    )
  } else {
    body = (
      <div aria-busy={list.isPlaceholderData || undefined} className={styles.results}>
        <Table
          columns={columns}
          rows={list.data.items}
          rowKey={(item) => item.reservation_id}
          caption="Randevu listesi"
        />
        <Pagination
          total={list.data.total}
          page={list.data.page}
          pageSize={PAGE_SIZE}
          ofNoun="randevudan"
          onPageChange={(page) => change({ page })}
        />
      </div>
    )
  }

  return (
    <Page
      title="Randevular"
      breadcrumb={[{ label: 'Randevular' }]}
      actions={
        <LinkButton to="/randevular/yeni" icon={<PlusIcon />}>
          Üye İçin Randevu
        </LinkButton>
      }
    >
      <Card>
        <Toolbar>
          <DateInput
            aria-label="Randevu günü"
            className={styles.day}
            value={filters.day}
            onChange={(event) => change({ day: event.target.value })}
          />
          <Checkbox
            label="Sonraki günler de"
            checked={filters.andLater}
            disabled={!filters.day}
            onChange={(event) => change({ andLater: event.target.checked })}
          />
          <Select
            aria-label="Alan"
            value={filters.facilityId}
            onChange={(event) => change({ facilityId: event.target.value })}
          >
            <option value="">Tüm Alanlar</option>
            {(areas.data?.items ?? []).map((area) => (
              <option key={area.facility_id} value={area.facility_id}>
                {area.name}
              </option>
            ))}
          </Select>
          <Select
            aria-label="Durum"
            value={filters.status}
            onChange={(event) => change({ status: event.target.value as Status })}
          >
            <option value="">Tüm Durumlar</option>
            <option value={VALID}>Geçerli (iptal ve ertelenen hariç)</option>
            {STATUSES.map((status) => (
              <option key={status} value={status}>
                {reservationStatusLabel[status]}
              </option>
            ))}
          </Select>
        </Toolbar>
        {body}
      </Card>
      {cancelling ? (
        <ConfirmDialog
          open
          title="Randevu iptal edilsin mi?"
          confirmLabel="Randevuyu İptal Et"
          tone="danger"
          busy={cancel.isPending}
          onConfirm={() => cancel.mutate(cancelling.reservation_id)}
          onCancel={() => setCancelling(null)}
        >
          {cancelling.member_name}: {cancelling.facility_name}, {slotText(cancelling)}. Bu randevu
          için saat hakkı kullanıldıysa iade edilir. Üyeye bildirim gönderilir.
        </ConfirmDialog>
      ) : null}
    </Page>
  )
}
