/**
 * Bakım & Onarım — route /bakim (DESIGN_REFERENCE §3 "Maintenance arrangement").
 * Owner: Hilana (hilananassar).
 * [F2] #18: tab Bakım Planları (FR-27, FR-28) with filters saha, bakım türü and aktif/pasif,
 *   sorted by the next date; "Bakım Planı Ekle".
 * [F3] #19: tab Bakım Kayıtları (FR-29, FR-31, FR-32) with filters saha, date range and type;
 *   "Bakım Kaydı Ekle" for facilities and serial-numbered equipment.
 *
 * Teknik Personel writes; the Yönetici reads (system-architecture §5).
 */
import { useQuery } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { useSearchParams } from 'react-router'
import { usePermission } from '../../shared/hooks/useAuth'
import { maintenanceTypeLabel } from '../../shared/labels/tr'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Checkbox, Select } from '../../shared/ui/Field'
import { PlusIcon } from '../../shared/ui/icons'
import { Page } from '../../shared/ui/Page'
import { TabPanel, Tabs } from '../../shared/ui/Tabs'
import { Toolbar } from '../../shared/ui/Toolbar'
import { facilitiesApi, facilityKeys } from '../facilities/api'
import {
  MAINTENANCE_TYPES,
  NO_RECORD_FILTERS,
  type MaintenanceType,
  type PlanFilters,
  type RecordFilters,
} from './api'
import { MaintenancePlanModal } from './MaintenancePlanModal'
import { MaintenanceRecordModal } from './MaintenanceRecordModal'
import { PlanList } from './PlanList'
import { RecordFilterFields, RecordList } from './RecordList'

type TabKey = 'planlar' | 'kayitlar'
const TABS = [
  { key: 'planlar', label: 'Bakım Planları' },
  { key: 'kayitlar', label: 'Bakım Kayıtları' },
] as const satisfies readonly { key: TabKey; label: string }[]
const TAB_PREFIX = 'bakim'

const DEFAULT_PLAN_FILTERS: PlanFilters = {
  facilityId: '',
  maintenanceType: '',
  active: 'true',
  page: 1,
}
const DEFAULT_RECORD_FILTERS: RecordFilters = { facilityId: '', ...NO_RECORD_FILTERS }
const FACILITY_OPTIONS = { q: '', status: '', availableOnly: false, page: 1 } as const

export function MaintenancePage() {
  const { hasRole } = usePermission()
  const canWrite = hasRole('TEKNIK_PERSONEL')
  const [tab, setTab] = useState<TabKey>('planlar')
  const [adding, setAdding] = useState<'plan' | 'record' | null>(null)

  const addPlan = canWrite ? (
    <Button variant="secondary" icon={<PlusIcon />} onClick={() => setAdding('plan')}>
      Bakım Planı Ekle
    </Button>
  ) : undefined
  const addRecord = canWrite ? (
    <Button icon={<PlusIcon />} onClick={() => setAdding('record')}>
      Bakım Kaydı Ekle
    </Button>
  ) : undefined

  return (
    <Page
      title="Bakım & Onarım"
      breadcrumb={[{ label: 'Bakım & Onarım' }]}
      actions={
        canWrite ? (
          <>
            {addPlan}
            {addRecord}
          </>
        ) : undefined
      }
    >
      <Card>
        <Tabs
          tabs={TABS}
          value={tab}
          onChange={setTab}
          label="Bakım & Onarım bölümleri"
          idPrefix={TAB_PREFIX}
        />
        <TabPanel idPrefix={TAB_PREFIX} tabKey={tab}>
          {tab === 'planlar' ? (
            <PlansTab emptyAction={addPlan} />
          ) : (
            <RecordsTab emptyAction={addRecord} />
          )}
        </TabPanel>
      </Card>

      {adding === 'plan' ? <MaintenancePlanModal onClose={() => setAdding(null)} /> : null}
      {adding === 'record' ? <MaintenanceRecordModal onClose={() => setAdding(null)} /> : null}
    </Page>
  )
}

function useAllFacilities() {
  return useQuery({
    queryKey: [...facilityKeys.list(FACILITY_OPTIONS), 'all'],
    queryFn: ({ signal }) => facilitiesApi.list(FACILITY_OPTIONS, signal, 100),
  })
}

function FacilitySelect({
  value,
  onChange,
}: {
  value: number | ''
  onChange: (value: number | '') => void
}) {
  const facilities = useAllFacilities()
  return (
    <Select
      aria-label="Saha"
      name="facility"
      value={value}
      onChange={(event) => onChange(event.target.value ? Number(event.target.value) : '')}
    >
      <option value="">Tüm sahalar</option>
      {facilities.data?.items.map((facility) => (
        <option key={facility.facility_id} value={facility.facility_id}>
          {facility.name}
        </option>
      ))}
    </Select>
  )
}

function PlansTab({ emptyAction }: { emptyAction?: ReactNode }) {
  // The dashboard card opens the page with ?durum=YAKLASAN.
  const [params] = useSearchParams()
  const [filters, setFilters] = useState<PlanFilters>(() => ({
    ...DEFAULT_PLAN_FILTERS,
    dueSoon: params.get('durum') === 'YAKLASAN',
  }))
  const update = (change: Partial<PlanFilters>) =>
    setFilters((current) => ({ ...current, page: 1, ...change }))
  const filtersActive =
    filters.facilityId !== '' ||
    filters.maintenanceType !== '' ||
    filters.active !== DEFAULT_PLAN_FILTERS.active ||
    !!filters.dueSoon

  return (
    <>
      <Toolbar>
        <FacilitySelect
          value={filters.facilityId}
          onChange={(facilityId) => update({ facilityId })}
        />
        <Select
          aria-label="Bakım türü"
          name="maintenance_type"
          value={filters.maintenanceType}
          onChange={(event) =>
            update({ maintenanceType: event.target.value as MaintenanceType | '' })
          }
        >
          <option value="">Tüm bakım türleri</option>
          {MAINTENANCE_TYPES.map((type) => (
            <option key={type} value={type}>
              {maintenanceTypeLabel[type]}
            </option>
          ))}
        </Select>
        <Checkbox
          label="Yalnız yaklaşan ve gecikenler"
          checked={!!filters.dueSoon}
          onChange={(event) => update({ dueSoon: event.target.checked })}
        />
        <Checkbox
          label="Pasifleri göster"
          checked={filters.active === ''}
          onChange={(event) => update({ active: event.target.checked ? '' : 'true' })}
        />
      </Toolbar>
      <PlanList
        filters={filters}
        onPageChange={(page) => setFilters((current) => ({ ...current, page }))}
        filtersActive={filtersActive}
        onClearFilters={() => setFilters(DEFAULT_PLAN_FILTERS)}
        emptyAction={emptyAction}
      />
    </>
  )
}

function RecordsTab({ emptyAction }: { emptyAction?: ReactNode }) {
  const [filters, setFilters] = useState<RecordFilters>(DEFAULT_RECORD_FILTERS)
  const update = (change: Partial<RecordFilters>) =>
    setFilters((current) => ({ ...current, page: 1, ...change }))
  const filtersActive =
    filters.facilityId !== '' ||
    filters.maintenanceType !== '' ||
    filters.dateFrom !== '' ||
    filters.dateTo !== ''

  return (
    <>
      <Toolbar>
        <FacilitySelect
          value={filters.facilityId}
          onChange={(facilityId) => update({ facilityId })}
        />
        <RecordFilterFields filters={filters} onChange={update} />
      </Toolbar>
      <RecordList
        filters={filters}
        onPageChange={(page) => setFilters((current) => ({ ...current, page }))}
        filtersActive={filtersActive}
        onClearFilters={() => setFilters(DEFAULT_RECORD_FILTERS)}
        emptyAction={emptyAction}
      />
    </>
  )
}
