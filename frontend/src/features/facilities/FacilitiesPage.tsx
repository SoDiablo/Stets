/**
 * Saha Yönetimi — facility list, route /sahalar (FR-23 … FR-26).
 * Owner: Hilana (hilananassar) — [F1] #17, M2-HIL-01.
 *
 * Every role reads the list; only the Yönetici adds and edits facilities (BR-17); Yönetici and
 * Teknik Personel change the status with a reason (FR-25). A used facility is closed with the
 * status "Kullanıma Kapalı" (P-04); one that was never used can be deleted (#178).
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { formatNumber } from '../../shared/format'
import { usePermission } from '../../shared/hooks/useAuth'
import { facilityStatusLabel, facilityStatusTone } from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Button, IconButton } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Checkbox, Select } from '../../shared/ui/Field'
import { EditIcon, FieldIcon, PlusIcon } from '../../shared/ui/icons'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, NoResults, Skeleton } from '../../shared/ui/States'
import { CellText, Pagination, Table, type Column } from '../../shared/ui/Table'
import { SearchInput, Toolbar } from '../../shared/ui/Toolbar'
import { useDeletable } from '../records/deletable'
import { DeleteRecord } from '../records/DeleteRecord'
import {
  FACILITY_STATUSES,
  PAGE_SIZE,
  facilitiesApi,
  facilityKeys,
  type Facility,
  type FacilityFilters,
  type FacilityStatus,
} from './api'
import { AREA_TYPES, areaTypeLabel, type AreaType } from './area-types'
import { FacilityFormModal } from './FacilityFormModal'
import { StatusChangeModal } from './StatusChangeModal'
import styles from './Facilities.module.css'

const NO_FILTERS: FacilityFilters = {
  q: '',
  status: '',
  availableOnly: false,
  page: 1,
  areaType: '',
}

type FormTarget = { mode: 'create' } | { mode: 'edit'; facility: Facility }

export function FacilitiesPage() {
  const { hasRole } = usePermission()
  const canDefine = hasRole('YONETICI')
  const canChangeStatus = hasRole('YONETICI', 'TEKNIK_PERSONEL')
  // "Kapanış Ekle" on the dashboard: choose the area, its closure form opens.
  const [params] = useSearchParams()
  const closing = canChangeStatus && params.get('islem') === 'kapanis'

  const [filters, setFilters] = useState<FacilityFilters>(NO_FILTERS)
  // Changing the key clears the search box when "Filtreleri Temizle" is used.
  const [searchKey, setSearchKey] = useState(0)
  const [formTarget, setFormTarget] = useState<FormTarget | null>(null)
  const [statusTarget, setStatusTarget] = useState<Facility | null>(null)

  const facilities = useQuery({
    queryKey: facilityKeys.list(filters),
    queryFn: ({ signal }) => facilitiesApi.list(filters, signal),
    placeholderData: keepPreviousData,
  })

  const deletable = useDeletable(
    'facilities',
    facilities.data?.items.map((facility) => facility.facility_id),
  )

  const filtersActive =
    filters.q !== '' || filters.status !== '' || filters.availableOnly || !!filters.areaType
  const update = (change: Partial<FacilityFilters>) =>
    setFilters((current) => ({ ...current, page: 1, ...change }))
  const clearFilters = () => {
    setFilters(NO_FILTERS)
    setSearchKey((key) => key + 1)
  }

  const columns: Column<Facility>[] = [
    {
      key: 'name',
      header: 'Saha',
      render: (facility) => (
        <CellText
          main={
            <Link
              className={styles.link}
              to={`/sahalar/${facility.facility_id}${closing ? '?sekme=kapanislar&yeni=1' : ''}`}
            >
              {facility.name}
            </Link>
          }
          sub={facility.facility_type}
        />
      ),
    },
    {
      key: 'area',
      header: 'Alan türü',
      render: (facility) => areaTypeLabel[facility.area_type] ?? facility.area_type,
    },
    { key: 'surface', header: 'Zemin', render: (facility) => facility.surface_type ?? '—' },
    {
      key: 'capacity',
      header: 'Kapasite',
      align: 'num',
      render: (facility) =>
        facility.capacity != null ? `${formatNumber(facility.capacity)} kişi` : '—',
    },
    { key: 'location', header: 'Konum', render: (facility) => facility.location ?? '—' },
    {
      key: 'status',
      header: 'Durum',
      render: (facility) => (
        <Badge tone={facilityStatusTone[facility.status]}>
          {facilityStatusLabel[facility.status]}
        </Badge>
      ),
    },
  ]
  if (canDefine || canChangeStatus) {
    columns.push({
      key: 'actions',
      header: 'İşlemler',
      align: 'actions',
      render: (facility) => (
        <span className={styles.actions}>
          {canChangeStatus ? (
            <Button
              variant="ghost"
              aria-label={`${facility.name}: durumu değiştir`}
              onClick={() => setStatusTarget(facility)}
            >
              Durumu Değiştir
            </Button>
          ) : null}
          {canDefine ? (
            <IconButton
              label={`${facility.name}: düzenle`}
              onClick={() => setFormTarget({ mode: 'edit', facility })}
            >
              <EditIcon />
            </IconButton>
          ) : null}
          <DeleteRecord
            kind="facilities"
            id={facility.facility_id}
            name={facility.name}
            listKey={facilityKeys.all}
            deletable={deletable}
            onPassive={() => setStatusTarget(facility)}
          />
        </span>
      ),
    })
  }

  const data = facilities.data
  let body
  if (facilities.isPending) {
    body = <Skeleton lines={6} label="Sahalar yükleniyor" />
  } else if (facilities.isError) {
    body = (
      <ErrorState onRetry={() => void facilities.refetch()}>
        {facilities.error instanceof ApiError ? facilities.error.message : undefined}
      </ErrorState>
    )
  } else if (data && data.items.length === 0 && filtersActive) {
    body = <NoResults query={filters.q || undefined} noun="saha" onClear={clearFilters} />
  } else if (data && data.items.length === 0) {
    body = (
      <EmptyState
        icon={<FieldIcon />}
        title="Henüz saha yok"
        action={
          canDefine ? (
            <Button icon={<PlusIcon />} onClick={() => setFormTarget({ mode: 'create' })}>
              Yeni Saha
            </Button>
          ) : undefined
        }
      >
        {canDefine
          ? 'İlk sahayı "Yeni Saha" ile ekleyin.'
          : 'Sahalar Yönetici tarafından tanımlandığında burada görünür.'}
      </EmptyState>
    )
  } else if (data) {
    body = (
      <div aria-busy={facilities.isFetching || undefined} className={styles.results}>
        <Table
          columns={columns}
          rows={data.items}
          rowKey={(facility) => facility.facility_id}
          caption="Saha listesi"
        />
        <Pagination
          total={data.total}
          page={data.page}
          pageSize={PAGE_SIZE}
          ofNoun="sahadan"
          onPageChange={(page) => setFilters((current) => ({ ...current, page }))}
        />
      </div>
    )
  }

  return (
    <Page
      title="Saha Yönetimi"
      breadcrumb={[{ label: 'Saha Yönetimi' }]}
      actions={
        canDefine ? (
          <Button icon={<PlusIcon />} onClick={() => setFormTarget({ mode: 'create' })}>
            Yeni Saha
          </Button>
        ) : undefined
      }
    >
      <Card>
        <Toolbar>
          <SearchInput
            key={searchKey}
            label="Saha ara"
            placeholder="Saha adı ara"
            onSearch={(q) => update({ q })}
          />
          <Select
            aria-label="Durum"
            name="status"
            value={filters.status}
            onChange={(event) => update({ status: event.target.value as FacilityStatus | '' })}
          >
            <option value="">Tüm Durumlar</option>
            {FACILITY_STATUSES.map((status) => (
              <option key={status} value={status}>
                {facilityStatusLabel[status]}
              </option>
            ))}
          </Select>
          <Select
            aria-label="Alan türü"
            name="area_type"
            value={filters.areaType ?? ''}
            onChange={(event) => update({ areaType: event.target.value as AreaType | '' })}
          >
            <option value="">Tüm Alan Türleri</option>
            {AREA_TYPES.map((type) => (
              <option key={type} value={type}>
                {areaTypeLabel[type]}
              </option>
            ))}
          </Select>
          <Checkbox
            label="Yalnız kullanıma uygun sahalar"
            checked={filters.availableOnly}
            onChange={(event) => update({ availableOnly: event.target.checked })}
          />
        </Toolbar>
        {closing ? (
          <InlineAlert tone="info" title="Kapanış ekle: ">
            kapatılacak sahanın adına basın.
          </InlineAlert>
        ) : null}
        {body}
      </Card>

      {formTarget ? (
        <FacilityFormModal
          key={formTarget.mode === 'edit' ? formTarget.facility.facility_id : 'new'}
          facility={formTarget.mode === 'edit' ? formTarget.facility : undefined}
          onClose={() => setFormTarget(null)}
        />
      ) : null}

      {statusTarget ? (
        <StatusChangeModal
          key={statusTarget.facility_id}
          facility={statusTarget}
          onClose={() => setStatusTarget(null)}
        />
      ) : null}
    </Page>
  )
}
