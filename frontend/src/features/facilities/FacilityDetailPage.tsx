/**
 * Saha Detay ve Çim Bakımı — screen 9.5, route /sahalar/:id (FR-24, FR-25, FR-27, FR-28).
 * Owner: Hilana (hilananassar) — [F1] #17: tabs Genel Bilgiler and Durum Geçmişi;
 * [F2] #18: tab Planlanan Bakımlar with "Bakım Planı Ekle" (Teknik Personel).
 * [F3] #19: tab Bakım Geçmişi (FR-31: date range and type filters) with "Bakım Kaydı Ekle".
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { formatDate, formatDateTime, formatNumber } from '../../shared/format'
import { usePermission } from '../../shared/hooks/useAuth'
import { facilityStatusLabel, facilityStatusTone } from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { ClockIcon, EditIcon, PlusIcon } from '../../shared/ui/icons'
import { Checkbox } from '../../shared/ui/Field'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import { Pagination, Table, type Column } from '../../shared/ui/Table'
import { TabPanel, Tabs } from '../../shared/ui/Tabs'
import { Toolbar } from '../../shared/ui/Toolbar'
import { NO_RECORD_FILTERS, type PlanFilters, type RecordFilters } from '../maintenance/api'
import { MaintenancePlanModal } from '../maintenance/MaintenancePlanModal'
import { MaintenanceRecordModal } from '../maintenance/MaintenanceRecordModal'
import { PlanList } from '../maintenance/PlanList'
import { RecordFilterFields, RecordList } from '../maintenance/RecordList'
import {
  PAGE_SIZE,
  facilitiesApi,
  facilityKeys,
  type FacilityDetail,
  type FacilityStatusChangeEntry,
} from './api'
import { areaTypeLabel, isSupportArea } from './area-types'
import { ClosuresSection } from './ClosuresSection'
import { FacilityFormModal } from './FacilityFormModal'
import { StatusChangeModal } from './StatusChangeModal'
import styles from './Facilities.module.css'

type TabKey = 'genel' | 'gecmis' | 'planlar' | 'durum' | 'kapanislar'
const TABS = [
  { key: 'genel', label: 'Genel Bilgiler' },
  { key: 'gecmis', label: 'Bakım Geçmişi' },
  { key: 'planlar', label: 'Planlanan Bakımlar' },
  { key: 'durum', label: 'Durum Geçmişi' },
  // P3-Hi3 (#132): Yönetici and Teknik Personel only.
  { key: 'kapanislar', label: 'Kapanışlar' },
] as const satisfies readonly { key: TabKey; label: string }[]
const TAB_PREFIX = 'saha-detay'

const BREADCRUMB = [{ label: 'Saha Yönetimi', to: '/sahalar' }, { label: 'Saha Detayları' }]

export function FacilityDetailPage() {
  const { id } = useParams()
  const facilityId = Number(id)
  const validId = Number.isInteger(facilityId) && facilityId > 0
  const { hasRole } = usePermission()
  const [params] = useSearchParams()
  const [tab, setTab] = useState<TabKey>(
    params.get('sekme') === 'kapanislar' && hasRole('YONETICI', 'TEKNIK_PERSONEL')
      ? 'kapanislar'
      : 'genel',
  )
  const [editing, setEditing] = useState(false)
  const [changingStatus, setChangingStatus] = useState(false)

  const detail = useQuery({
    queryKey: facilityKeys.detail(facilityId),
    queryFn: ({ signal }) => facilitiesApi.get(facilityId, signal),
    enabled: validId,
  })

  if (
    !validId ||
    (detail.isError && detail.error instanceof ApiError && detail.error.status === 404)
  ) {
    return (
      <Page title="Saha bulunamadı" breadcrumb={BREADCRUMB}>
        <Card>
          <EmptyState title="Saha bulunamadı">
            Aradığınız saha kayıtlı değil. Saha Yönetimi listesinden bir saha seçin.
          </EmptyState>
        </Card>
      </Page>
    )
  }
  if (detail.isPending) {
    return (
      <Page title="Saha Detayları" breadcrumb={BREADCRUMB}>
        <Card padded>
          <Skeleton lines={6} label="Saha yükleniyor" />
        </Card>
      </Page>
    )
  }
  if (detail.isError) {
    return (
      <Page title="Saha Detayları" breadcrumb={BREADCRUMB}>
        <Card>
          <ErrorState title="Saha yüklenemedi" onRetry={() => void detail.refetch()}>
            {detail.error instanceof ApiError ? detail.error.message : undefined}
          </ErrorState>
        </Card>
      </Page>
    )
  }

  const facility = detail.data
  return (
    <Page
      title={facility.name}
      breadcrumb={BREADCRUMB}
      actions={
        <>
          {hasRole('YONETICI') ? (
            <Button variant="secondary" icon={<EditIcon />} onClick={() => setEditing(true)}>
              Düzenle
            </Button>
          ) : null}
          {hasRole('YONETICI', 'TEKNIK_PERSONEL') ? (
            <Button onClick={() => setChangingStatus(true)}>Durumu Değiştir</Button>
          ) : null}
        </>
      }
    >
      <div className={styles.detail}>
        <FacilityCard facility={facility} />
        <Card>
          <Tabs
            tabs={TABS.filter(
              (item) =>
                (item.key !== 'planlar' && item.key !== 'kapanislar') ||
                hasRole('YONETICI', 'TEKNIK_PERSONEL'),
            )}
            value={tab}
            onChange={setTab}
            label="Saha detay bölümleri"
            idPrefix={TAB_PREFIX}
          />
          <TabPanel idPrefix={TAB_PREFIX} tabKey={tab}>
            {tab === 'genel' ? (
              <>
                <GeneralInfo facility={facility} />
                {isSupportArea(facility.area_type) ? null : <SupportAreas facility={facility} />}
              </>
            ) : null}
            {tab === 'gecmis' ? <MaintenanceHistory facility={facility} /> : null}
            {tab === 'planlar' ? <PlannedMaintenance facility={facility} /> : null}
            {tab === 'durum' ? <StatusHistory facilityId={facility.facility_id} /> : null}
            {tab === 'kapanislar' && hasRole('YONETICI', 'TEKNIK_PERSONEL') ? (
              <ClosuresSection facilityId={facility.facility_id} />
            ) : null}
          </TabPanel>
        </Card>
      </div>

      {editing ? <FacilityFormModal facility={facility} onClose={() => setEditing(false)} /> : null}
      {changingStatus ? (
        <StatusChangeModal facility={facility} onClose={() => setChangingStatus(false)} />
      ) : null}
    </Page>
  )
}

function FacilityCard({ facility }: { facility: FacilityDetail }) {
  return (
    <Card className={styles.facilityCard}>
      <div className={styles.photo} role="img" aria-label="Saha görseli yer tutucu" />
      <div className={styles.facilityBody}>
        <div className={styles.facilityHead}>
          <h2>{facility.name}</h2>
          <Badge tone={facilityStatusTone[facility.status]}>
            {facilityStatusLabel[facility.status]}
          </Badge>
        </div>
        <dl className={styles.kv}>
          <div>
            <dt>Tür</dt>
            <dd>{facility.facility_type}</dd>
          </div>
          <div>
            <dt>Zemin</dt>
            <dd>{facility.surface_type ?? '—'}</dd>
          </div>
          <div>
            <dt>Çalışma saatleri</dt>
            <dd>
              {facility.opens_at.slice(0, 5)}–{facility.closes_at.slice(0, 5)}
            </dd>
          </div>
          <div>
            <dt>Kapasite</dt>
            <dd>{facility.capacity != null ? `${formatNumber(facility.capacity)} kişi` : '—'}</dd>
          </div>
          <div>
            <dt>Konum</dt>
            <dd>{facility.location ?? '—'}</dd>
          </div>
          <div>
            <dt>Alan türü</dt>
            <dd>{areaTypeLabel[facility.area_type] ?? facility.area_type}</dd>
          </div>
          <div>
            <dt>QR/turnike</dt>
            <dd>{facility.qr_enabled ? 'Etkin' : 'Kapalı'}</dd>
          </div>
          {isSupportArea(facility.area_type) ? (
            <div>
              <dt>Bağlı olduğu spor alanı</dt>
              <dd>
                {facility.parent_facility_id != null ? (
                  <Link className={styles.link} to={`/sahalar/${facility.parent_facility_id}`}>
                    {facility.parent_facility_name}
                  </Link>
                ) : (
                  'Bağlı spor alanı yok'
                )}
              </dd>
            </div>
          ) : null}
        </dl>
      </div>
    </Card>
  )
}

function GeneralInfo({ facility }: { facility: FacilityDetail }) {
  return (
    <dl className={`${styles.kv} ${styles.general}`}>
      <div>
        <dt>Son bakım tarihi</dt>
        <dd>
          {facility.last_maintenance_date
            ? formatDate(facility.last_maintenance_date)
            : 'Henüz bakım kaydı yok'}
        </dd>
      </div>
      <div>
        <dt>Sonraki bakım tarihi</dt>
        <dd>
          {facility.next_maintenance_date
            ? formatDate(facility.next_maintenance_date)
            : 'Planlanmış bakım yok'}
        </dd>
      </div>
      <div>
        <dt>Açık arıza</dt>
        <dd>{formatNumber(facility.open_fault_count)}</dd>
      </div>
    </dl>
  )
}

/** P3-Hi1 (#130): changing rooms, showers and common areas linked to this sport area. */
function SupportAreas({ facility }: { facility: FacilityDetail }) {
  return (
    <section className={styles.supportAreas} aria-labelledby="destek-alanlari">
      <h3 id="destek-alanlari">Destek alanları</h3>
      {facility.support_areas.length === 0 ? (
        <p className={styles.muted}>
          Bu spor alanına bağlı soyunma odası, duş veya ortak alan yok.
        </p>
      ) : (
        <ul className={styles.supportList}>
          {facility.support_areas.map((area) => (
            <li key={area.facility_id}>
              <Link className={styles.link} to={`/sahalar/${area.facility_id}`}>
                {area.name}
              </Link>
              <span className={styles.muted}>{areaTypeLabel[area.area_type]}</span>
              <Badge tone={facilityStatusTone[area.status]}>
                {facilityStatusLabel[area.status]}
              </Badge>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

/** Bakım Geçmişi (FR-31): this facility's records, newest first; every role reads it. */
function MaintenanceHistory({ facility }: { facility: FacilityDetail }) {
  const { hasRole } = usePermission()
  const empty: RecordFilters = { facilityId: facility.facility_id, ...NO_RECORD_FILTERS }
  const [filters, setFilters] = useState<RecordFilters>(empty)
  const [adding, setAdding] = useState(false)
  const update = (change: Partial<RecordFilters>) =>
    setFilters((current) => ({ ...current, page: 1, ...change }))
  const filtersActive =
    filters.maintenanceType !== '' || filters.dateFrom !== '' || filters.dateTo !== ''
  const addButton = hasRole('TEKNIK_PERSONEL') ? (
    <Button icon={<PlusIcon />} onClick={() => setAdding(true)}>
      Bakım Kaydı Ekle
    </Button>
  ) : undefined

  return (
    <>
      {addButton ? <div className={styles.panelHead}>{addButton}</div> : null}
      <Toolbar>
        <RecordFilterFields filters={filters} onChange={update} />
      </Toolbar>
      <RecordList
        filters={filters}
        onPageChange={(page) => setFilters((current) => ({ ...current, page }))}
        hideTarget
        filtersActive={filtersActive}
        onClearFilters={() => setFilters(empty)}
      />
      {adding ? (
        <MaintenanceRecordModal
          facility={{
            facility_id: facility.facility_id,
            name: facility.name,
            area_type: facility.area_type,
          }}
          onClose={() => setAdding(false)}
        />
      ) : null}
    </>
  )
}

/** Planlanan Bakımlar (FR-27, FR-28): this facility's plans; the passive ones on request. */
function PlannedMaintenance({ facility }: { facility: FacilityDetail }) {
  const { hasRole } = usePermission()
  const [page, setPage] = useState(1)
  const [passive, setPassive] = useState(false)
  const [adding, setAdding] = useState(false)
  const filters: PlanFilters = {
    facilityId: facility.facility_id,
    maintenanceType: '',
    active: passive ? '' : 'true',
    page,
  }
  const addButton = hasRole('TEKNIK_PERSONEL') ? (
    <Button variant="secondary" icon={<PlusIcon />} onClick={() => setAdding(true)}>
      Bakım Planı Ekle
    </Button>
  ) : undefined

  return (
    <>
      {addButton ? <div className={styles.panelHead}>{addButton}</div> : null}
      <Toolbar>
        <Checkbox
          label="Pasifleri göster"
          checked={passive}
          onChange={(event) => {
            setPassive(event.target.checked)
            setPage(1)
          }}
        />
      </Toolbar>
      <PlanList filters={filters} onPageChange={setPage} hideFacility />
      {adding ? (
        <MaintenancePlanModal
          facility={{
            facility_id: facility.facility_id,
            name: facility.name,
            area_type: facility.area_type,
          }}
          onClose={() => setAdding(false)}
        />
      ) : null}
    </>
  )
}

const historyColumns: Column<FacilityStatusChangeEntry>[] = [
  { key: 'time', header: 'Tarih', render: (row) => formatDateTime(row.changed_at) },
  {
    key: 'old',
    header: 'Önceki durum',
    render: (row) =>
      row.old_status ? (
        <Badge tone={facilityStatusTone[row.old_status]}>
          {facilityStatusLabel[row.old_status]}
        </Badge>
      ) : (
        '—'
      ),
  },
  {
    key: 'new',
    header: 'Yeni durum',
    render: (row) => (
      <Badge tone={facilityStatusTone[row.new_status]}>{facilityStatusLabel[row.new_status]}</Badge>
    ),
  },
  { key: 'reason', header: 'Gerekçe', render: (row) => row.reason },
  { key: 'user', header: 'Değiştiren', render: (row) => row.changed_by_name },
]

function StatusHistory({ facilityId }: { facilityId: number }) {
  const [page, setPage] = useState(1)
  const history = useQuery({
    queryKey: facilityKeys.history(facilityId, page),
    queryFn: ({ signal }) => facilitiesApi.history(facilityId, page, signal),
    placeholderData: keepPreviousData,
  })

  if (history.isPending) return <Skeleton lines={4} label="Durum geçmişi yükleniyor" />
  if (history.isError) {
    return (
      <ErrorState onRetry={() => void history.refetch()}>
        {history.error instanceof ApiError ? history.error.message : undefined}
      </ErrorState>
    )
  }
  if (history.data.items.length === 0) {
    return (
      <EmptyState icon={<ClockIcon />} title="Durum değişikliği yok" level={3}>
        Saha eklendiğinden beri durumu değiştirilmedi.
      </EmptyState>
    )
  }
  return (
    <div aria-busy={history.isFetching || undefined} className={styles.results}>
      <Table
        columns={historyColumns}
        rows={history.data.items}
        rowKey={(row) => row.history_id}
        caption="Durum geçmişi"
      />
      <Pagination
        total={history.data.total}
        page={history.data.page}
        pageSize={PAGE_SIZE}
        ofNoun="kayıttan"
        onPageChange={setPage}
      />
    </div>
  )
}
