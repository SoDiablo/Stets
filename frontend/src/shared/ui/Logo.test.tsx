import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { StetsMark } from './Logo'

describe('StetsMark', () => {
  it('is decorative next to the word STETS', () => {
    const { container } = render(<StetsMark />)

    expect(container.querySelector('svg')).toHaveAttribute('aria-hidden', 'true')
    expect(screen.queryByRole('img')).not.toBeInTheDocument()
  })

  it('is a named image when it stands alone', () => {
    render(<StetsMark title="STETS işareti" />)

    expect(screen.getByRole('img', { name: 'STETS işareti' })).toBeInTheDocument()
  })

  it('gives every instance its own gradient (several marks on one page)', () => {
    const { container } = render(
      <>
        <StetsMark />
        <StetsMark />
      </>,
    )

    const ids = [...container.querySelectorAll('linearGradient')].map((g) => g.id)
    expect(new Set(ids).size).toBe(2)
    const fills = [...container.querySelectorAll('path[fill^="url("]')].map((p) =>
      p.getAttribute('fill'),
    )
    expect(fills).toEqual(ids.map((id) => `url(#${id})`))
  })
})
