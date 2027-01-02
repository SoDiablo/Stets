/**
 * Parts every report tab shares (UI-4): the date range of the toolbar and the result area
 * (loading, error, empty, no results, table with pagination). Owner: Kusai (SoDiablo).
 */
import type { UseQueryResult } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { Button } from '../../shared/ui/Button'
import { useToast } from '../../shared/ui/toast-context'
import type { Page } from '../../shared/api/client'
import { ApiError } from '../../shared/api/client'
import { DateInput } from '../../shared/ui/Field'
import { InlineAlert } from '../../shared/ui/InlineAlert'
import { EmptyState, ErrorState, NoResults, Skeleton } from '../../shared/ui/States'
import { Pagination, Table, type Column } from '../../shared/ui/Table'
import {
  PAGE_SIZE,
  downloadReport,
  invalidRange,
  saveFile,
  type ExportFormat,
  type EXPORT_TYPES,
} from './api'
import styles from './Reports.module.css'

export interface PlainCellProps {
  main: ReactNode
  sub?: ReactNode
}

/** Like the shared CellText, but in normal weight: for secondary columns (Miktar, Not). */
export function PlainCell({ main, sub }: PlainCellProps) {
  return (
    <span className={styles.plainCell}>
      <span>{main}</span>
      {sub ? <span className={styles.cellSub}>{sub}</span> : null}
    </span>
  )
}

export interface ExportButtonsProps {
  tab: keyof typeof EXPORT_TYPES
  /** The tab's filters without the page (`exportFilters[tab](filters)`). */
  filters: Record<string, string>
  /** While the filters cannot be run (backwards range, category without a product). */
  disabled?: boolean
}

const FORMAT_LABEL: Record<ExportFormat, string> = { pdf: 'PDF', xlsx: 'Excel' }

/** "PDF indir" / "Excel indir": every row of the current filters, not only this page. */
export function ExportButtons({ tab, filters, disabled }: ExportButtonsProps) {
  const toast = useToast()
  const [busy, setBusy] = useState<ExportFormat | null>(null)

  async function run(format: ExportFormat) {
    setBusy(format)
    try {
      const file = await downloadReport(tab, format, filters)
      saveFile(file)
      toast.show(`${FORMAT_LABEL[format]} dosyası indirildi: ${file.fileName}`)
    } catch (error) {
      toast.show(
        error instanceof ApiError ? error.message : 'Rapor indirilemedi. Lütfen tekrar deneyin.',
        'error',
      )
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className={`${styles.exportActions} ${styles.noPrint}`}>
      {(['pdf', 'xlsx'] as const).map((format) => (
        <Button
          key={format}
          variant="secondary"
          disabled={disabled || (busy !== null && busy !== format)}
          busy={busy === format}
          busyText="Hazırlanıyor…"
          onClick={() => void run(format)}
        >
          {FORMAT_LABEL[format]} indir
        </Button>
      ))}
    </div>
  )
}

export interface DateRangeProps {
  /** Which date, shown before the fields, when the report has more than one ("Bitiş"). */
  label?: string
  from: string
  to: string
  onChange: (range: { date_from: string; date_to: string }) => void
}

/** "Başlangıç tarihi" – "Bitiş tarihi" for the toolbar of a report. */
export function DateRange({ label, from, to, onChange }: DateRangeProps) {
  return (
    <div className={styles.dateRange}>
      {label ? <span aria-hidden="true">{label}:</span> : null}
      <DateInput
        aria-label={label ? `${label} tarihi: en erken` : 'Başlangıç tarihi'}
        className={styles.dateInput}
        value={from}
        max={to || undefined}
        onChange={(event) => onChange({ date_from: event.target.value, date_to: to })}
      />
      <span className={styles.dateDash} aria-hidden="true">
        –
      </span>
      <DateInput
        aria-label={label ? `${label} tarihi: en geç` : 'Bitiş tarihi'}
        className={styles.dateInput}
        value={to}
        min={from || undefined}
        onChange={(event) => onChange({ date_from: from, date_to: event.target.value })}
      />
    </div>
  )
}

export interface ReportResultProps<Row> {
  query: UseQueryResult<Page<Row>>
  columns: readonly Column<Row>[]
  rowKey: (row: Row) => number
  caption: string
  /** "üründen", "hareketten" … for "20 üründen 1–20 gösteriliyor". */
  ofNoun: string
  /** "ürün", "hareket" … for the "no results" state. */
  noun: string
  emptyTitle: string
  emptyText: string
  filtered: boolean
  onClear: () => void
  onPageChange: (page: number) => void
  /** Set when the date range is backwards; the query is then disabled. */
  range?: { from: string; to: string }
}

export function ReportResult<Row>({
  query,
  columns,
  rowKey,
  caption,
  ofNoun,
  noun,
  emptyTitle,
  emptyText,
  filtered,
  onClear,
  onPageChange,
  range,
}: ReportResultProps<Row>) {
  if (range && invalidRange(range.from, range.to)) {
    return (
      <div className={styles.notice}>
        <InlineAlert tone="warning" title="Tarih aralığı geçersiz. ">
          Başlangıç tarihi bitiş tarihinden sonra olamaz.
        </InlineAlert>
      </div>
    )
  }
  if (query.isPending) return <Skeleton lines={5} label={`${caption} yükleniyor`} />
  if (query.isError) {
    return (
      <ErrorState onRetry={() => void query.refetch()}>
        {query.error instanceof ApiError ? query.error.message : undefined}
      </ErrorState>
    )
  }
  const data = query.data
  if (data.items.length === 0) {
    return filtered ? (
      <NoResults noun={noun} onClear={onClear} />
    ) : (
      <EmptyState title={emptyTitle} level={3}>
        {emptyText}
      </EmptyState>
    )
  }
  return (
    <div aria-busy={query.isFetching || undefined} className={styles.results}>
      <Table columns={columns} rows={data.items} rowKey={rowKey} caption={caption} />
      <div className={styles.pagination}>
        <Pagination
          total={data.total}
          page={data.page}
          pageSize={PAGE_SIZE}
          ofNoun={ofNoun}
          onPageChange={onPageChange}
        />
      </div>
    </div>
  )
}
