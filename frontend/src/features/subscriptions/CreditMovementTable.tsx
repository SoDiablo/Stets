/** Hour-credit ledger of one subscription (insert-only `credit_movements`, newest first). */
import { formatDateTime } from '../../shared/format'
import { EmptyState } from '../../shared/ui/States'
import { CellText, Table, type Column } from '../../shared/ui/Table'
import { creditMovementLabel, creditPoolLabel, signedHours } from './labels'
import styles from './Subscriptions.module.css'
import type { CreditMovementRow } from './types'

const columns: Column<CreditMovementRow>[] = [
  { key: 'date', header: 'Tarih', render: (row) => formatDateTime(row.created_at) },
  {
    key: 'type',
    header: 'Hareket',
    render: (row) => (
      <CellText main={creditMovementLabel[row.movement_type]} sub={row.note ?? undefined} />
    ),
  },
  { key: 'pool', header: 'Hak türü', render: (row) => creditPoolLabel[row.pool] },
  {
    key: 'hours',
    header: 'Saat',
    align: 'num',
    render: (row) => <span className={styles.hours}>{signedHours(row.hours)}</span>,
  },
  {
    key: 'reservation',
    header: 'Randevu',
    render: (row) => (row.reservation_id === null ? '—' : `#${row.reservation_id}`),
  },
  { key: 'by', header: 'İşlemi yapan', render: (row) => row.created_by_name ?? 'Sistem' },
]

export function CreditMovementTable({ rows }: { rows: readonly CreditMovementRow[] }) {
  if (rows.length === 0) {
    return (
      <EmptyState title="Saat hareketi yok" level={3}>
        Paket saatleri, randevu kullanımları, iadeler ve telafi hakları burada listelenir.
      </EmptyState>
    )
  }
  return (
    <Table
      columns={columns}
      rows={rows}
      rowKey={(row) => row.movement_id}
      caption="Saat hareketleri"
    />
  )
}
