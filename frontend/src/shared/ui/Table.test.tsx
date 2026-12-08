import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { pageWindow } from './page-window'
import { CellText, Pagination, Table, type Column } from './Table'

interface Row {
  id: number
  name: string
  stock: number
}

const columns: Column<Row>[] = [
  { key: 'name', header: 'Ürün Adı', render: (r) => <CellText main={r.name} sub="SN-001" /> },
  { key: 'stock', header: 'Stok', render: (r) => r.stock, align: 'num' },
  {
    key: 'actions',
    header: 'İşlemler',
    render: () => <button type="button">Düzenle</button>,
    align: 'actions',
  },
]

describe('Table', () => {
  it('renders a named table with header cells and rows', () => {
    render(
      <Table
        caption="Ürün listesi"
        columns={columns}
        rows={[
          { id: 1, name: 'Futbol Topu', stock: 1250 },
          { id: 2, name: 'Krampon', stock: 3 },
        ]}
        rowKey={(r) => r.id}
      />,
    )

    const table = screen.getByRole('table', { name: 'Ürün listesi' })
    expect(
      within(table)
        .getAllByRole('columnheader')
        .map((th) => th.textContent),
    ).toEqual(['Ürün Adı', 'Stok', 'İşlemler'])
    expect(within(table).getAllByRole('row')).toHaveLength(3)
  })

  it('labels every cell for the stacked mobile layout', () => {
    render(
      <Table
        caption="Ürünler"
        columns={columns}
        rows={[{ id: 1, name: 'Top', stock: 5 }]}
        rowKey={(r) => r.id}
      />,
    )

    const cells = screen.getAllByRole('cell')
    expect(cells.map((td) => td.getAttribute('data-l'))).toEqual(['Ürün Adı', 'Stok', 'İşlemler'])
    expect(cells[0]).toHaveTextContent('TopSN-001')
  })
})

describe('Pagination', () => {
  it('summarises the range with Turkish number format', () => {
    render(
      <Pagination total={1250} page={2} pageSize={20} onPageChange={() => {}} ofNoun="üründen" />,
    )

    expect(screen.getByText('1.250 üründen 21–40 gösteriliyor')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Sayfa 2' })).toHaveAttribute('aria-current', 'page')
  })

  it('moves between pages and stops at the ends', async () => {
    const onPageChange = vi.fn()
    render(<Pagination total={45} page={1} pageSize={20} onPageChange={onPageChange} />)

    expect(screen.getByRole('button', { name: 'Önceki sayfa' })).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: 'Sonraki sayfa' }))
    await userEvent.click(screen.getByRole('button', { name: 'Sayfa 3' }))

    expect(onPageChange.mock.calls).toEqual([[2], [3]])
  })

  it('shows no page buttons for a single page and handles an empty list', () => {
    render(<Pagination total={0} page={1} pageSize={20} onPageChange={() => {}} />)

    expect(screen.getByText('0 kayıttan 0–0 gösteriliyor')).toBeInTheDocument()
    expect(screen.queryByRole('button')).not.toBeInTheDocument()
  })

  it('keeps first, last and the neighbours of the current page', () => {
    expect(pageWindow(1, 7)).toEqual([1, 2, 'gap', 7])
    expect(pageWindow(4, 7)).toEqual([1, 'gap', 3, 4, 5, 'gap', 7])
    expect(pageWindow(2, 3)).toEqual([1, 2, 3])
  })
})
