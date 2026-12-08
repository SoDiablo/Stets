import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { Button, IconButton } from './Button'
import { EditIcon } from './icons'

describe('Button', () => {
  it('is a non-submitting button by default and runs its action', async () => {
    const onClick = vi.fn()
    render(<Button onClick={onClick}>Zimmet Ver</Button>)

    const button = screen.getByRole('button', { name: 'Zimmet Ver' })
    await userEvent.click(button)

    expect(button).toHaveAttribute('type', 'button')
    expect(onClick).toHaveBeenCalledOnce()
  })

  it('while busy: disabled, aria-busy and the progress text', async () => {
    const onClick = vi.fn()
    render(
      <Button busy busyText="Kaydediliyor…" onClick={onClick}>
        Kaydet
      </Button>,
    )

    const button = screen.getByRole('button', { name: 'Kaydediliyor…' })
    await userEvent.click(button)

    expect(button).toBeDisabled()
    expect(button).toHaveAttribute('aria-busy', 'true')
    expect(onClick).not.toHaveBeenCalled()
    // A spinner shows progress; it is hidden from screen readers (the text says it).
    expect(button.querySelector('[aria-hidden="true"]')).not.toBeNull()
  })

  it('has a large size for the login form', () => {
    render(<Button size="lg">Giriş Yap</Button>)

    expect(screen.getByRole('button', { name: 'Giriş Yap' }).className).toMatch(/lg/)
  })

  it('applies the variant', () => {
    render(<Button variant="danger">Pasife Al</Button>)

    expect(screen.getByRole('button', { name: 'Pasife Al' }).className).toMatch(/danger/)
  })
})

describe('IconButton', () => {
  it('always has a Turkish accessible name', () => {
    render(
      <IconButton label="Düzenle">
        <EditIcon />
      </IconButton>,
    )

    expect(screen.getByRole('button', { name: 'Düzenle' })).toHaveAttribute('title', 'Düzenle')
  })
})
