import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import { Button } from './Button'
import { Page } from './Page'

function renderPage(wide?: boolean) {
  return render(
    <MemoryRouter>
      <main>
        <Page
          title="Ürün / Stok Listesi"
          breadcrumb={[{ label: 'Stok Yönetimi' }, { label: 'Ürün Listesi' }]}
          actions={<Button>Yeni Ürün Ekle</Button>}
          wide={wide}
        >
          <p>İçerik</p>
        </Page>
      </main>
    </MemoryRouter>,
  )
}

describe('Page', () => {
  it('uses the centered 1280 px column by default', () => {
    const { container } = renderPage()

    const page = container.querySelector('[data-page-width]')
    expect(page).toHaveAttribute('data-page-width', 'default')
    // The shell's content block widens only for direct children marked "wide".
    expect(page?.parentElement?.tagName).toBe('MAIN')
    expect(
      screen.getByRole('heading', { level: 1, name: 'Ürün / Stok Listesi' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Yeni Ürün Ekle' })).toBeInTheDocument()
    expect(screen.getByText('İçerik')).toBeInTheDocument()
  })

  it('marks itself wide when asked (list and table pages with many columns)', () => {
    const { container } = renderPage(true)

    expect(container.querySelector('[data-page-width]')).toHaveAttribute('data-page-width', 'wide')
    expect(screen.getByRole('navigation', { name: 'Konum' })).toHaveTextContent(
      'Stok YönetimiÜrün Listesi',
    )
  })
})
