/**
 * Denetim Kayıtları - route /denetim (FR-42), Yönetici only.
 * UI-2: shared page header, one-row filter bar, coloured Turkish action badges, readable
 * entity names and key/value details (never raw JSON), 20 rows per page.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router'
import { ApiError } from '../../shared/api/client'
import { formatDateTime } from '../../shared/format'
import { roleLabel, type RoleName } from '../../shared/labels/tr'
import { Badge } from '../../shared/ui/Badge'
import { Button } from '../../shared/ui/Button'
import { Card } from '../../shared/ui/Card'
import { DateInput, Select } from '../../shared/ui/Field'
import { Page } from '../../shared/ui/Page'
import { EmptyState, ErrorState, Skeleton } from '../../shared/ui/States'
import { CellText, Pagination, Table, type Column } from '../../shared/ui/Table'
import { Toolbar } from '../../shared/ui/Toolbar'
import {
  ACTION_LABELS,
  actionKind,
  actionLabel,
  detailParts,
  entityText,
  type ActionKind,
} from './audit-labels'
import {
  EMPTY_NAMES,
  NO_FILTERS,
  PAGE_SIZE,
  auditApi,
  auditKeys,
  type AuditFilters,
  type AuditLog,
  type NameBook,
} from './api'
import styles from './AuditPage.module.css'

/** The shared Badge has five tones; purple, orange and teal are added by a wrapper class. */
const BADGE_TONE: Record<ActionKind, 'neutral' | 'danger' | 'info'> = {
  neutral: 'neutral',
  danger: 'danger',
  stock: 'info',
  assignment: 'neutral',
  scrap: 'neutral',
  status: 'neutral',
}

function ActionBadge({ log }: { log: AuditLog }) {
  const kind = actionKind(log)
  return (
    <span className={styles[kind]} title={log.action}>
      <Badge tone={BADGE_TONE[kind]}>{actionLabel(log.action)}</Badge>
    </span>
  )
}

function Details({ log, names }: { log: AuditLog; names: NameBook }) {
  const parts = detailParts(log, names)
  if (parts.length === 0) return <span className={styles.muted}>—</span>
  return (
    <ul className={styles.details}>
      {parts.map((part) => (
        <li key={part.key}>
          <span className={styles.detailKey}>{part.label}:</span> {part.value}
        </li>
      ))}
    </ul>
  )
}

export function AuditPage() {
  const [filters, setFilters] = useState<AuditFilters>(NO_FILTERS)
  const query = useQuery({
    queryKey: auditKeys.list(filters),
    queryFn: ({ signal }) => auditApi.list(filters, signal),
    placeholderData: keepPreviousData,
  })
  const users = useQuery({
    queryKey: auditKeys.users,
    queryFn: ({ signal }) => auditApi.users(signal),
    staleTime: 5 * 60 * 1000,
  })
  // Names of products, persons, pitches and categories the rows point to (by id).
  const nameBook = useQuery({
    queryKey: auditKeys.names,
    queryFn: ({ signal }) => auditApi.names(signal),
    staleTime: 5 * 60 * 1000,
  })
  const names: NameBook = {
    ...(nameBook.data ?? EMPTY_NAMES),
    user: Object.fromEntries(
      (users.data?.items ?? []).map((user) => [user.user_id, user.full_name]),
    ) as Record<number, string>,
  }

  const update = (change: Partial<AuditFilters>) =>
    setFilters((current) => ({ ...current, page: 1, ...change }))
  const filtersActive =
    filters.action !== '' ||
    filters.user_id !== '' ||
    filters.date_from !== '' ||
    filters.date_to !== ''

  const columns: Column<AuditLog>[] = [
    {
      key: 'date',
      header: 'Tarih',
      render: (log) => <span className={styles.nowrap}>{formatDateTime(log.created_at)}</span>,
    },
    {
      key: 'user',
      header: 'Kullanıcı',
      render: (log) => (
        <CellText
          main={
            log.user_name ?? (log.action === 'LOGIN_FAILED' ? 'Bilinmeyen kullanıcı' : 'Sistem')
          }
          sub={log.user_role ? (roleLabel[log.user_role as RoleName] ?? undefined) : undefined}
        />
      ),
    },
    { key: 'action', header: 'İşlem', render: (log) => <ActionBadge log={log} /> },
    {
      key: 'entity',
      header: 'Varlık',
      render: (log) => {
        const entity = entityText(log, names)
        return entity.to ? (
          <Link className={styles.link} to={entity.to}>
            {entity.text}
          </Link>
        ) : (
          entity.text
        )
      },
    },
    { key: 'details', header: 'Detay', render: (log) => <Details log={log} names={names} /> },
  ]

  const data = query.data
  let body
  if (query.isPending) {
    body = <Skeleton lines={6} label="Denetim kayıtları yükleniyor" />
  } else if (query.isError) {
    body = (
      <ErrorState onRetry={() => void query.refetch()}>
        {query.error instanceof ApiError ? query.error.message : undefined}
      </ErrorState>
    )
  } else if (data && data.items.length === 0) {
    body = (
      <EmptyState title="Denetim kaydı bulunamadı">
        {filtersActive ? 'Filtreleri değiştirip tekrar deneyin.' : 'Henüz kayıtlı işlem yok.'}
      </EmptyState>
    )
  } else if (data) {
    body = (
      <div aria-busy={query.isFetching || undefined} className={styles.results}>
        <Table
          columns={columns}
          rows={data.items}
          rowKey={(log) => log.audit_id}
          caption="Denetim kayıtları"
        />
        <Pagination
          total={data.total}
          page={data.page}
          pageSize={PAGE_SIZE}
          ofNoun="kayıttan"
          onPageChange={(page) => setFilters((current) => ({ ...current, page }))}
        />
      </div>
    )
  }

  return (
    <Page title="Denetim Kayıtları" breadcrumb={[{ label: 'Denetim Kayıtları' }]} wide>
      <Card>
        <Toolbar>
          <Select
            aria-label="İşlem"
            name="action"
            value={filters.action}
            onChange={(event) => update({ action: event.target.value })}
          >
            <option value="">Tüm İşlemler</option>
            {Object.entries(ACTION_LABELS).map(([code, label]) => (
              <option key={code} value={code}>
                {label}
              </option>
            ))}
          </Select>
          <Select
            aria-label="Kullanıcı"
            name="user_id"
            value={filters.user_id}
            onChange={(event) => update({ user_id: event.target.value })}
          >
            <option value="">Tüm Kullanıcılar</option>
            {(users.data?.items ?? []).map((user) => (
              <option key={user.user_id} value={String(user.user_id)}>
                {user.full_name}
              </option>
            ))}
          </Select>
          <label className={styles.dateField}>
            <span>Başlangıç</span>
            <DateInput
              aria-label="Başlangıç tarihi"
              value={filters.date_from}
              max={filters.date_to || undefined}
              onChange={(event) => update({ date_from: event.target.value })}
            />
          </label>
          <label className={styles.dateField}>
            <span>Bitiş</span>
            <DateInput
              aria-label="Bitiş tarihi"
              value={filters.date_to}
              min={filters.date_from || undefined}
              onChange={(event) => update({ date_to: event.target.value })}
            />
          </label>
          <Button
            variant="secondary"
            disabled={!filtersActive}
            onClick={() => setFilters(NO_FILTERS)}
          >
            Temizle
          </Button>
        </Toolbar>
        {body}
      </Card>
    </Page>
  )
}
