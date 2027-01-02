/** "Tahsilat" report (#182): what was received each month, by method, and what is still owed. */
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Money } from '../../shared/ui/Money'
import type { Column } from '../../shared/ui/Table'
import { Toolbar } from '../../shared/ui/Toolbar'
import { reportKeys, reportsApi, type CollectionReportRow } from './api'
import { ExportButtons, ReportResult } from './ReportResult'
import styles from './Reports.module.css'

const monthName = new Intl.DateTimeFormat('tr-TR', {
  month: 'long',
  year: 'numeric',
  timeZone: 'UTC',
})

const columns: Column<CollectionReportRow>[] = [
  {
    key: 'month',
    header: 'Ay',
    render: (row) => <strong>{monthName.format(new Date(row.month))}</strong>,
  },
  { key: 'cash', header: 'Nakit', align: 'num', render: (row) => <Money value={row.cash} /> },
  { key: 'card', header: 'Kart', align: 'num', render: (row) => <Money value={row.card} /> },
  {
    key: 'transfer',
    header: 'Havale',
    align: 'num',
    render: (row) => <Money value={row.transfer} />,
  },
  {
    key: 'collected',
    header: 'Toplam tahsilat',
    align: 'num',
    render: (row) => (
      <strong>
        <Money value={row.collected} />
      </strong>
    ),
  },
  {
    key: 'outstanding',
    header: 'Kalan alacak',
    align: 'num',
    render: (row) => <Money value={row.outstanding} />,
  },
]

export function CollectionReport() {
  const [page, setPage] = useState(1)
  const months = useQuery({
    queryKey: reportKeys.collections(page),
    queryFn: ({ signal }) => reportsApi.collections(page, signal),
    placeholderData: keepPreviousData,
  })

  return (
    <>
      <Toolbar>
        <span className={styles.muted}>
          Kalan alacak: o ay başlayan açık aboneliklerin ödenmemiş tutarı.
        </span>
        <ExportButtons tab="tahsilat" filters={{}} />
      </Toolbar>
      <ReportResult
        query={months}
        columns={columns}
        rowKey={(row) => Number(row.month.replaceAll('-', ''))}
        caption="Aylık tahsilat raporu"
        ofNoun="aydan"
        noun="ay"
        emptyTitle="Tahsilat yok"
        emptyText="Ödemeler sayfasında kaydedilen ödemeler burada ay ay toplanır."
        filtered={false}
        onClear={() => undefined}
        onPageChange={setPage}
      />
    </>
  )
}
