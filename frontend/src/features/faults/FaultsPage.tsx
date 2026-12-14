/**
 * Arıza Takibi — screen 9.6, route /arizalar (FR-33, FR-34, FR-35).
 * Owner: Hilana (hilananassar) — [F5] #21.
 *
 * Left: "Arıza Bildirimi Oluştur" (every role). Right: "Arıza Listesi" (Tarih, Ekipman / Saha,
 * Durum, Öncelik) with a status filter; "Detay" opens the fault with the next step for
 * Teknik Personel. Scrap request/approval and the unusable list are postponed (MVP_PLAN §2).
 */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { usePermission } from '../../shared/hooks/useAuth'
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
  type FaultStatus,
  type UnusableEquipment,
} from './api'
import { FaultDetailModal } from './FaultDetailModal'
import { FaultReportForm } from './FaultReportForm'
import styles from './Faults.module.css'

const NO_FILTERS: FaultFilters = { status: '', page: 1 }

export function FaultsPage() {
  const { hasRole } = usePermission()
  const queryClient = useQueryClient()
  const [filters, setFilters] = useState<FaultFilters>(NO_FILTERS)
  const [openFault, setOpenFault] = useState<number | null>(null)
  const [unusableFilters, setUnusableFilters] = useState({ q: '', reason: '', page: 1 })

  const faults = useQuery({
    queryKey: faultKeys.list(filters),
    queryFn: ({ signal }) => faultsApi.list(filters, signal),
    placeholderData: keepPreviousData,
  })
  const unusable = useQuery({
    queryKey: faultKeys.unusable(unusableFilters),
    queryFn: ({ signal }) => faultsApi.unusable(unusableFilters, signal),
    placeholderData: keepPreviousData,
  })
  const scrapRequests = useQuery({
    queryKey: faultKeys.scrapRequests,
    queryFn: ({ signal }) => faultsApi.scrapRequests('BEKLIYOR', signal),
    enabled: hasRole('YONETICI'),
  })
  const decideScrap = useMutation({
    mutationFn: ({ id, approve }: { id: number; approve: boolean }) =>
      approve ? faultsApi.approveScrap(id) : faultsApi.rejectScrap(id),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: faultKeys.scrapRequests }),
  })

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
        <Badge tone={faultStatusTone[fault.status]}>{faultStatusLabel[fault.status]}</Badge>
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
  const unusableColumns: Column<UnusableEquipment>[] = [
    { key: 'name', header: 'Ürün', render: (item) => item.name },
    { key: 'category', header: 'Kategori', render: (item) => item.category.category_name },
    {
      key: 'quantity',
      header: 'Miktar / Seri No',
      render: (item) => `${item.faulty_qty} / ${item.stock_qty} · ${item.serial_no ?? '—'}`,
    },
    {
      key: 'reason',
      header: 'Neden',
      render: (item) =>
        item.reason === 'arizali'
          ? 'Arızalı'
          : item.reason === 'hurdaya_ayrilmis'
            ? 'Hurdaya ayrılmış'
            : 'Pasif',
    },
    { key: 'faults', header: 'İlgili arıza', render: (item) => item.fault_ids.join(', ') || '—' },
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
                setFilters({ status: event.target.value as FaultStatus | '', page: 1 })
              }
            >
              <option value="">Tüm durumlar</option>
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
      <Card>
        <h2 className={styles.cardTitle}>Kullanılamaz Ekipmanlar</h2>
        <Toolbar>
          <input
            aria-label="Kullanılamaz ekipman ara"
            placeholder="Ürün ara"
            value={unusableFilters.q}
            onChange={(event) =>
              setUnusableFilters({ q: event.target.value, reason: unusableFilters.reason, page: 1 })
            }
          />
          <Select
            aria-label="Kullanılamaz ekipman nedeni"
            value={unusableFilters.reason}
            onChange={(event) =>
              setUnusableFilters({ q: unusableFilters.q, reason: event.target.value, page: 1 })
            }
          >
            <option value="">Tüm nedenler</option>
            <option value="arizali">Arızalı</option>
            <option value="hurdaya_ayrilmis">Hurdaya ayrılmış</option>
            <option value="pasif">Pasif</option>
          </Select>
        </Toolbar>
        {unusable.isPending ? (
          <Skeleton lines={3} label="Kullanılamaz ekipmanlar yükleniyor" />
        ) : null}
        {unusable.data && unusable.data.items.length > 0 ? (
          <Table
            columns={unusableColumns}
            rows={unusable.data.items}
            rowKey={(item) => item.equipment_id}
            caption="Kullanılamaz ekipman listesi"
          />
        ) : null}
        {unusable.data && unusable.data.items.length === 0 ? (
          <EmptyState title="Kullanılamaz ekipman yok" level={3}>
            Arızalı, hurdaya ayrılmış veya pasif ekipman bulunmuyor.
          </EmptyState>
        ) : null}
      </Card>
      {hasRole('YONETICI') ? (
        <Card>
          <h2 className={styles.cardTitle}>Hurda Talepleri</h2>
          {scrapRequests.data?.length ? (
            <ul>
              {scrapRequests.data.map((request) => (
                <li key={request.request_id}>
                  Arıza #{request.fault_id} · {request.quantity} adet · {request.reason}
                  <Button
                    onClick={() => decideScrap.mutate({ id: request.request_id, approve: true })}
                    disabled={decideScrap.isPending}
                  >
                    Onayla
                  </Button>
                  <Button
                    variant="secondary"
                    onClick={() => decideScrap.mutate({ id: request.request_id, approve: false })}
                    disabled={decideScrap.isPending}
                  >
                    Reddet
                  </Button>
                </li>
              ))}
            </ul>
          ) : (
            <p>Bekleyen hurda talebi yok.</p>
          )}
        </Card>
      ) : null}

      {openFault !== null ? (
        <FaultDetailModal key={openFault} faultId={openFault} onClose={() => setOpenFault(null)} />
      ) : null}
    </Page>
  )
}
