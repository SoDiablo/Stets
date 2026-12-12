/**
 * Bakım & Onarım — route /bakim (DESIGN_REFERENCE §3 "Maintenance arrangement").
 * Owner: Hilana (hilananassar). [F2] #18: tab Bakım Planları (FR-27, FR-28) with filters
 * saha, bakım türü and aktif/pasif, sorted by the next date; "Bakım Planı Ekle".
 *
 * Teknik Personel writes; the Yönetici reads (system-architecture §5).
 */
import { useQuery } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { usePermission } from '../../shared/hooks/useAuth'
import { maintenanceTypeLabel } from '../../shared/labels/tr'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Select } from '../../shared/ui/Field'
import { PlusIcon } from '../../shared/ui/icons'
import { Page } from '../../shared/ui/Page'
import { TabPanel, Tabs } from '../../shared/ui/Tabs'
import { Toolbar } from '../../shared/ui/Toolbar'
import { facilitiesApi, facilityKeys } from '../facilities/api'
import { MAINTENANCE_TYPES, type MaintenanceType, type PlanFilters } from './api'
import { MaintenancePlanModal } from './MaintenancePlanModal'
import { PlanList } from './PlanList'

type TabKey = 'planlar'
const TABS = [{ key: 'planlar', label: 'Bakım Planları' }] as const satisfies readonly {
  key: TabKey
  label: string
}[]
const TAB_PREFIX = 'bakim'

const DEFAULT_PLAN_FILTERS: PlanFilters = {
  facilityId: '',
  maintenanceType: '',
  active: 'true',
  page: 1,
}
const FACILITY_OPTIONS = { q: '', status: '', availableOnly: false, page: 1 } as const

export function MaintenancePage() {
  const { hasRole } = usePermission()
  const canWrite = hasRole('TEKNIK_PERSONEL')
  const [tab, setTab] = useState<TabKey>('planlar')
  const [addingPlan, setAddingPlan] = useState(false)

  const addPlan = canWrite ? (
    <Button variant="secondary" icon={<PlusIcon />} onClick={() => setAddingPlan(true)}>
      Bakım Planı Ekle
    </Button>
  ) : undefined

  return (
    <Page title="Bakım & Onarım" breadcrumb={[{ label: 'Bakım & Onarım' }]} actions={addPlan}>
      <Card>
        <Tabs
          tabs={TABS}
          value={tab}
          onChange={setTab}
          label="Bakım & Onarım bölümleri"
          idPrefix={TAB_PREFIX}
        />
        <TabPanel idPrefix={TAB_PREFIX} tabKey={tab}>
          <PlansTab emptyAction={addPlan} />
        </TabPanel>
      </Card>

      {addingPlan ? <MaintenancePlanModal onClose={() => setAddingPlan(false)} /> : null}
    </Page>
  )
}

function PlansTab({ emptyAction }: { emptyAction?: ReactNode }) {
  const [filters, setFilters] = useState<PlanFilters>(DEFAULT_PLAN_FILTERS)
  const facilities = useQuery({
    queryKey: [...facilityKeys.list(FACILITY_OPTIONS), 'all'],
    queryFn: ({ signal }) => facilitiesApi.list(FACILITY_OPTIONS, signal, 100),
  })

  const update = (change: Partial<PlanFilters>) =>
    setFilters((current) => ({ ...current, page: 1, ...change }))
  const filtersActive =
    filters.facilityId !== '' ||
    filters.maintenanceType !== '' ||
    filters.active !== DEFAULT_PLAN_FILTERS.active

  return (
    <>
      <Toolbar>
        <Select
          aria-label="Saha"
          name="facility"
          value={filters.facilityId}
          onChange={(event) =>
            update({ facilityId: event.target.value ? Number(event.target.value) : '' })
          }
        >
          <option value="">Tüm sahalar</option>
          {facilities.data?.items.map((facility) => (
            <option key={facility.facility_id} value={facility.facility_id}>
              {facility.name}
            </option>
          ))}
        </Select>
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
        <Select
          aria-label="Plan durumu"
          name="is_active"
          value={filters.active}
          onChange={(event) => update({ active: event.target.value as PlanFilters['active'] })}
        >
          <option value="true">Aktif planlar</option>
          <option value="false">Pasif planlar</option>
          <option value="">Tüm planlar</option>
        </Select>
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
