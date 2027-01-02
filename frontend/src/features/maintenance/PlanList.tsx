/**
 * Maintenance plan table (FR-27, FR-28): Bakım & Onarım → Bakım Planları (all facilities) and
 * Saha Detay → Planlanan Bakımlar (one facility). Sorted by the next date (server default).
 * Owner: Hilana (hilananassar) — [F2] #18.
 *
 * Teknik Personel records the maintenance of a plan ("Kaydet", [F3] #19), changes the period and
 * (de)activates plans; the Yönetici only reads (D-18) and may delete a plan that was
 * never used (#178).
 */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { ApiError } from '../../shared/api/client'
import { formatDate, formatNumber } from '../../shared/format'
import { usePermission } from '../../shared/hooks/useAuth'
import { maintenanceTypeLabel, planDueStateLabel, planDueStateTone } from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Button, IconButton } from '../../shared/ui/Button'
import { CalendarIcon, EditIcon } from '../../shared/ui/icons'
import { EmptyState, ErrorState, NoResults, Skeleton } from '../../shared/ui/States'
import { CellText, Pagination, Table, type Column } from '../../shared/ui/Table'
import { useToast } from '../../shared/ui/toast-context'
import { facilityKeys } from '../facilities/api'
import { useDeletable } from '../records/deletable'
import { DeleteRecord } from '../records/DeleteRecord'
import {
  PAGE_SIZE,
  maintenanceApi,
  maintenanceKeys,
  type MaintenancePlan,
  type PlanFilters,
} from './api'
import { MaintenanceRecordModal } from './MaintenanceRecordModal'
import { PlanPeriodModal } from './PlanPeriodModal'
import styles from './Maintenance.module.css'

export interface PlanListProps {
  filters: PlanFilters
  onPageChange: (page: number) => void
  /** Hide the Saha column (Saha Detay shows one facility). */
  hideFacility?: boolean
  filtersActive?: boolean
  onClearFilters?: () => void
  /** Shown in the empty state (e.g. the "Bakım Planı Ekle" button). */
  emptyAction?: ReactNode
}

export function PlanList({
  filters,
  onPageChange,
  hideFacility = false,
  filtersActive = false,
  onClearFilters,
  emptyAction,
}: PlanListProps) {
  const { hasRole } = usePermission()
  const canEdit = hasRole('TEKNIK_PERSONEL')
  const toast = useToast()
  const queryClient = useQueryClient()
  const [periodTarget, setPeriodTarget] = useState<MaintenancePlan | null>(null)
  const [recordTarget, setRecordTarget] = useState<MaintenancePlan | null>(null)

  const plans = useQuery({
    queryKey: maintenanceKeys.plans(filters),
    queryFn: ({ signal }) => maintenanceApi.listPlans(filters, signal),
    placeholderData: keepPreviousData,
  })

  const deletable = useDeletable(
    'maintenance-plans',
    plans.data?.items.map((plan) => plan.plan_id),
  )

  const toggle = useMutation({
    mutationFn: (plan: MaintenancePlan) =>
      maintenanceApi.updatePlan(plan.plan_id, { is_active: !plan.is_active }),
    onSuccess: (saved) => {
      void queryClient.invalidateQueries({ queryKey: maintenanceKeys.all })
      void queryClient.invalidateQueries({ queryKey: facilityKeys.all })
      const what = `${saved.facility_name}, ${maintenanceTypeLabel[saved.maintenance_type]}`
      toast.show(
        saved.is_active ? `Plan aktifleştirildi: ${what}.` : `Plan pasife alındı: ${what}.`,
      )
    },
    onError: (error) =>
      toast.show(error instanceof ApiError ? error.message : 'Plan güncellenemedi.', 'error'),
  })

  const columns: Column<MaintenancePlan>[] = []
  if (!hideFacility) {
    columns.push({
      key: 'facility',
      header: 'Saha',
      render: (plan) => <CellText main={plan.facility_name} />,
    })
  }
  columns.push(
    {
      key: 'type',
      header: 'Bakım türü',
      render: (plan) => maintenanceTypeLabel[plan.maintenance_type],
    },
    {
      key: 'period',
      header: 'Periyot',
      align: 'num',
      render: (plan) => `${formatNumber(plan.period_days)} gün`,
    },
    {
      key: 'last',
      header: 'Son bakım',
      render: (plan) => (plan.last_date ? formatDate(plan.last_date) : '—'),
    },
    { key: 'next', header: 'Sonraki bakım', render: (plan) => formatDate(plan.next_date) },
    {
      key: 'remaining',
      header: 'Kalan',
      align: 'num',
      render: (plan) => {
        const [year, month, day] = plan.next_date.split('-').map(Number)
        const next = Date.UTC(year, month - 1, day)
        const today = new Date()
        const todayUtc = Date.UTC(today.getFullYear(), today.getMonth(), today.getDate())
        const days = Math.ceil((next - todayUtc) / 86_400_000)
        return plan.is_active
          ? days < 0
            ? `${formatNumber(Math.abs(days))} gün gecikti`
            : `${formatNumber(days)} gün`
          : '—'
      },
    },
    {
      key: 'state',
      header: 'Durum',
      render: (plan) =>
        plan.due_state ? (
          <Badge tone={planDueStateTone[plan.due_state]}>{planDueStateLabel[plan.due_state]}</Badge>
        ) : (
          <Badge tone="neutral">Pasif</Badge>
        ),
    },
  )
  if (canEdit) {
    columns.push({
      key: 'actions',
      header: 'İşlemler',
      align: 'actions',
      render: (plan) => {
        const what = `${plan.facility_name} ${maintenanceTypeLabel[plan.maintenance_type]}`
        return (
          <span className={styles.actions}>
            {plan.is_active ? (
              <>
                <Button
                  variant="secondary"
                  aria-label={`${what}: bakım kaydet`}
                  onClick={() => setRecordTarget(plan)}
                >
                  Bakım Kaydı Ekle
                </Button>
                <IconButton
                  label={`${what}: periyodu değiştir`}
                  onClick={() => setPeriodTarget(plan)}
                >
                  <EditIcon />
                </IconButton>
              </>
            ) : null}
            <Button
              variant="ghost"
              aria-label={`${what}: ${plan.is_active ? 'pasife al' : 'aktifleştir'}`}
              busy={toggle.isPending && toggle.variables?.plan_id === plan.plan_id}
              onClick={() => toggle.mutate(plan)}
            >
              {plan.is_active ? 'Pasife Al' : 'Aktifleştir'}
            </Button>
          </span>
        )
      },
    })
  }

  if (deletable.size > 0) {
    columns.push({
      key: 'delete',
      header: 'İşlemler',
      align: 'actions',
      render: (plan) => (
        <DeleteRecord
          kind="maintenance-plans"
          id={plan.plan_id}
          name={`${plan.facility_name} ${maintenanceTypeLabel[plan.maintenance_type]}`}
          listKey={maintenanceKeys.all}
          deletable={deletable}
        />
      ),
    })
  }

  let body
  const data = plans.data
  if (plans.isPending) {
    body = <Skeleton lines={4} label="Bakım planları yükleniyor" />
  } else if (plans.isError) {
    body = (
      <ErrorState onRetry={() => void plans.refetch()}>
        {plans.error instanceof ApiError ? plans.error.message : undefined}
      </ErrorState>
    )
  } else if (data && data.items.length === 0 && filtersActive && onClearFilters) {
    body = <NoResults noun="bakım planı" onClear={onClearFilters} />
  } else if (data && data.items.length === 0) {
    body = (
      <EmptyState icon={<CalendarIcon />} title="Bakım planı yok" level={3} action={emptyAction}>
        {canEdit
          ? 'Periyodik bakımları "Bakım Planı Ekle" ile planlayın.'
          : 'Bakım planları Teknik Personel tarafından eklendiğinde burada görünür.'}
      </EmptyState>
    )
  } else if (data) {
    body = (
      <div aria-busy={plans.isFetching || undefined} className={styles.results}>
        <Table
          columns={columns}
          rows={data.items}
          rowKey={(plan) => plan.plan_id}
          caption="Bakım planları"
        />
        <Pagination
          total={data.total}
          page={data.page}
          pageSize={PAGE_SIZE}
          ofNoun="plandan"
          onPageChange={onPageChange}
        />
      </div>
    )
  }

  return (
    <>
      <p className={styles.planInfo}>
        Kalan gün, planlanan sonraki bakım tarihine göre hesaplanır. Teknik Personel bakım planı
        satırından doğrudan bakım kaydı ekleyebilir.
      </p>
      {body}
      {periodTarget ? (
        <PlanPeriodModal
          key={periodTarget.plan_id}
          plan={periodTarget}
          onClose={() => setPeriodTarget(null)}
        />
      ) : null}
      {recordTarget ? (
        <MaintenanceRecordModal
          key={recordTarget.plan_id}
          plan={recordTarget}
          onClose={() => setRecordTarget(null)}
        />
      ) : null}
    </>
  )
}
