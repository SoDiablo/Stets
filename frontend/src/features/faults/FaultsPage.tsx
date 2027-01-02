/**
 * Arıza Takibi — screen 9.6, route /arizalar (FR-33, FR-34, FR-35).
 * Owner: Hilana (hilananassar) — [F5] #21.
 *
 * Left: "Arıza Bildirimi Oluştur" (every role). Right: "Arıza Listesi" (Tarih, Ekipman / Saha,
 * Durum, Öncelik) with a status filter; "Detay" opens the fault with the next step for
 * Teknik Personel. Below: "Kullanılamaz Ekipmanlar" and "Hurda Talepleri" (UI-3:
 * UnusableEquipmentCard, ScrapRequestsCard) - the Depo Sorumlusu decides scrap requests (P3-L4,
 * #128); the Yönetici sees them read-only.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { usePermission } from '../../shared/hooks/useAuth'
import { useScrollToHash } from '../../shared/hooks/useScrollToHash'
import { ApiError } from '../../shared/api/client'
import { formatDateTime } from '../../shared/format'
import {
  faultSeverityLabel,
  faultSeverityTone,
  faultStatusLabel,
  faultStatusTone,
} from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { Select } from '../../shared/ui/Field'
import { WrenchIcon } from '../../shared/ui/icons'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, NoResults, Skeleton } from '../../shared/ui/States'
import { CellText, Pagination, Table, type Column } from '../../shared/ui/Table'
import { Toolbar } from '../../shared/ui/Toolbar'
import {
  FAULT_STATUSES,
  PAGE_SIZE,
  faultKeys,
  faultTargetName,
  faultsApi,
  type Fault,
  type FaultFilters,
} from './api'
import { FaultDetailModal } from './FaultDetailModal'
import { FaultReportForm } from './FaultReportForm'
import { ScrapRequestsCard } from './ScrapRequestsCard'
import { UnusableEquipmentCard } from './UnusableEquipmentCard'
import styles from './Faults.module.css'

const NO_FILTERS: FaultFilters = { status: '', page: 1 }

export function FaultsPage() {
  const { hasRole } = usePermission()
  // In the URL, so a notification can open one fault (P3-K3): /arizalar?ariza=12
  const [params, setParams] = useSearchParams()
  // The dashboard card opens the page with ?durum=ACIKLAR.
  const [filters, setFilters] = useState<FaultFilters>(() => ({
    ...NO_FILTERS,
    status: params.get('durum') === 'ACIKLAR' ? 'ACIKLAR' : '',
  }))
  const openFault = Number(params.get('ariza')) || null
  const setOpenFault = (id: number | null) =>
    setParams(id === null ? {} : { ariza: String(id) }, { replace: true, preventScrollReset: true })

  const faults = useQuery({
    queryKey: faultKeys.list(filters),
    queryFn: ({ signal }) => faultsApi.list(filters, signal),
    placeholderData: keepPreviousData,
  })

  useScrollToHash(!faults.isPending)

  const columns: Column<Fault>[] = [
    { key: 'date', header: 'Tarih', render: (fault) => formatDateTime(fault.reported_at) },
    {
      key: 'target',
      header: 'Ekipman / Saha',
      render: (fault) => (
        <CellText
          main={faultTargetName(fault)}
          sub={fault.target === 'SAHA' ? 'saha' : `ekipman · ${fault.affected_qty ?? 0} adet`}
        />
      ),
    },
    {
      key: 'status',
      header: 'Durum',
      render: (fault) => (
        <span className={styles.statusCell}>
          <Badge tone={faultStatusTone[fault.status]}>{faultStatusLabel[fault.status]}</Badge>
          {/* UI-6 / F2: a waiting scrap request is visible in the list. */}
          {fault.scrap_requested_at && fault.status !== 'HURDA' && fault.status !== 'COZULDU' ? (
            <Badge tone="warning">Hurda talebi bekliyor</Badge>
          ) : null}
        </span>
      ),
    },
    {
      key: 'severity',
      header: 'Öncelik',
      render: (fault) => (
        <Badge tone={faultSeverityTone[fault.severity]}>{faultSeverityLabel[fault.severity]}</Badge>
      ),
    },
    {
      key: 'actions',
      header: 'İşlemler',
      align: 'actions',
      render: (fault) => (
        <Button
          variant="ghost"
          aria-label={`Arıza ${fault.fault_id}: detay`}
          onClick={() => setOpenFault(fault.fault_id)}
        >
          Detay
        </Button>
      ),
    },
  ]

  const data = faults.data
  let body
  if (faults.isPending) {
    body = <Skeleton lines={5} label="Arızalar yükleniyor" />
  } else if (faults.isError) {
    body = (
      <ErrorState onRetry={() => void faults.refetch()}>
        {faults.error instanceof ApiError ? faults.error.message : undefined}
      </ErrorState>
    )
  } else if (data && data.items.length === 0 && filters.status !== '') {
    body = <NoResults noun="arıza" onClear={() => setFilters(NO_FILTERS)} />
  } else if (data && data.items.length === 0) {
    body = (
      <EmptyState icon={<WrenchIcon />} title="Arıza kaydı yok" level={3}>
        Bildirilen arızalar burada listelenir.
      </EmptyState>
    )
  } else if (data) {
    body = (
      <div aria-busy={faults.isFetching || undefined} className={styles.results}>
        <Table
          columns={columns}
          rows={data.items}
          rowKey={(fault) => fault.fault_id}
          caption="Arıza listesi"
        />
        <Pagination
          total={data.total}
          page={data.page}
          pageSize={PAGE_SIZE}
          ofNoun="arızadan"
          onPageChange={(page) => setFilters((current) => ({ ...current, page }))}
        />
      </div>
    )
  }

  return (
    <Page title="Arıza Takibi" breadcrumb={[{ label: 'Arıza Takibi' }]}>
      <div className={styles.page}>
        <div className={styles.layout}>
          <FaultReportForm />
          <Card>
            <div className={styles.listHead}>
              <h2 className={styles.cardTitle}>Arıza Listesi</h2>
            </div>
            <Toolbar>
              <Select
                aria-label="Durum"
                name="status"
                value={filters.status}
                onChange={(event) =>
                  setFilters({ status: event.target.value as FaultFilters['status'], page: 1 })
                }
              >
                <option value="">Tüm durumlar</option>
                <option value="ACIKLAR">Açık olanlar (tümü)</option>
                {FAULT_STATUSES.map((status) => (
                  <option key={status} value={status}>
                    {faultStatusLabel[status]}
                  </option>
                ))}
              </Select>
            </Toolbar>
            {body}
          </Card>
        </div>
        <UnusableEquipmentCard onOpenFault={setOpenFault} />
        {hasRole('DEPO_SORUMLUSU', 'YONETICI') ? (
          <ScrapRequestsCard onOpenFault={setOpenFault} canDecide={hasRole('DEPO_SORUMLUSU')} />
        ) : null}
      </div>

      {openFault !== null ? (
        <FaultDetailModal key={openFault} faultId={openFault} onClose={() => setOpenFault(null)} />
      ) : null}
    </Page>
  )
}
