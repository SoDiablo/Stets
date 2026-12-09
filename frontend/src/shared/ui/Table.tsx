import type { ReactNode } from 'react'
import { formatNumber } from '../format'
import { pageWindow } from './page-window'
import styles from './Table.module.css'

export interface Column<Row> {
  key: string
  /** Column header; also the label of the cell in the mobile card layout. */
  header: string
  render: (row: Row) => ReactNode
  /** `num`: right-aligned tabular numbers; `actions`: right-aligned row buttons. */
  align?: 'num' | 'actions'
}

export interface TableProps<Row> {
  columns: readonly Column<Row>[]
  rows: readonly Row[]
  rowKey: (row: Row) => string | number
  /** Accessible table name ("Ürün listesi"). */
  caption: string
}

/**
 * Data table. Under 640 px each row becomes a card with "label: value" lines (every cell gets
 * `data-l`). Render loading/empty/error states *instead of* the table (see States).
 */
export function Table<Row>({ columns, rows, rowKey, caption }: TableProps<Row>) {
  return (
    <div className={styles.wrap}>
      <table className={styles.table}>
        <caption className="visually-hidden">{caption}</caption>
        <thead>
          <tr>
            {columns.map((column) => (
              <th
                key={column.key}
                scope="col"
                className={column.align ? styles[column.align] : undefined}
              >
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={rowKey(row)}>
              {columns.map((column) => (
                <td
                  key={column.key}
                  data-l={column.header}
                  className={column.align ? styles[column.align] : undefined}
                >
                  {column.render(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export interface CellTextProps {
  main: ReactNode
  /** Second line in small muted text (serial number, e-mail). */
  sub?: ReactNode
}

/** Bold main value with an optional sub-line. */
export function CellText({ main, sub }: CellTextProps) {
  return (
    <span>
      <span className={styles.cellMain}>{main}</span>
      {sub !== undefined ? <span className={styles.cellSub}>{sub}</span> : null}
    </span>
  )
}

export interface PaginationProps {
  total: number
  page: number
  pageSize: number
  onPageChange: (page: number) => void
  /** Ablative noun for the summary: "128 üründen 1–20 gösteriliyor". */
  ofNoun?: string
}

export function Pagination({
  total,
  page,
  pageSize,
  onPageChange,
  ofNoun = 'kayıttan',
}: PaginationProps) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  const first = total === 0 ? 0 : (page - 1) * pageSize + 1
  const last = Math.min(total, page * pageSize)

  return (
    // Not "Sayfalar": that is the sidebar's name; two landmarks must not share one.
    <nav className={styles.pager} aria-label="Sayfa numaraları">
      <span>
        {formatNumber(total)} {ofNoun} {formatNumber(first)}–{formatNumber(last)} gösteriliyor
      </span>
      {pages > 1 ? (
        <ul className={styles.pages}>
          <li>
            <button
              type="button"
              aria-label="Önceki sayfa"
              disabled={page <= 1}
              onClick={() => onPageChange(page - 1)}
            >
              ‹
            </button>
          </li>
          {pageWindow(page, pages).map((item, index) =>
            item === 'gap' ? (
              <li key={`gap-${index}`} className={styles.gap} aria-hidden="true">
                …
              </li>
            ) : (
              <li key={item}>
                <button
                  type="button"
                  aria-label={`Sayfa ${item}`}
                  aria-current={item === page ? 'page' : undefined}
                  onClick={() => onPageChange(item)}
                >
                  {item}
                </button>
              </li>
            ),
          )}
          <li>
            <button
              type="button"
              aria-label="Sonraki sayfa"
              disabled={page >= pages}
              onClick={() => onPageChange(page + 1)}
            >
              ›
            </button>
          </li>
        </ul>
      ) : null}
    </nav>
  )
}
