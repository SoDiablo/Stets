import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { Button } from './Button'
import { ConfirmDialog } from './Modal'

function Harness({ onConfirm = () => {} }: { onConfirm?: () => void }) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <Button onClick={() => setOpen(true)}>Pasife Al</Button>
      <ConfirmDialog
        open={open}
        title="Ürün pasife alınsın mı?"
        confirmLabel="Pasife Al"
        onCancel={() => setOpen(false)}
        onConfirm={() => {
          onConfirm()
          setOpen(false)
        }}
      >
        Futbol Topu pasife alınırsa zimmet ve stok çıkışı için seçilemez.
      </ConfirmDialog>
    </>
  )
}

describe('ConfirmDialog', () => {
  it('opens as a labelled dialog with the consequence and focuses inside', async () => {
    render(<Harness />)

    await userEvent.click(screen.getByRole('button', { name: 'Pasife Al' }))

    const dialog = screen.getByRole('dialog', { name: 'Ürün pasife alınsın mı?' })
    expect(dialog).toHaveAttribute('open')
    expect(dialog).toHaveTextContent('Futbol Topu pasife alınırsa')
    expect(dialog).toContainElement(document.activeElement as HTMLElement)
  })

  it('"Vazgeç" closes and focus returns to the button that opened it', async () => {
    render(<Harness />)
    const trigger = screen.getByRole('button', { name: 'Pasife Al' })

    await userEvent.click(trigger)
    await userEvent.click(screen.getByRole('button', { name: 'Vazgeç' }))

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(trigger).toHaveFocus()
  })

  it('Esc closes without confirming', async () => {
    const onConfirm = vi.fn()
    render(<Harness onConfirm={onConfirm} />)

    await userEvent.click(screen.getByRole('button', { name: 'Pasife Al' }))
    // The browser turns Esc on a modal <dialog> into a `cancel` event.
    fireEvent(screen.getByRole('dialog'), new Event('cancel', { cancelable: true }))

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(onConfirm).not.toHaveBeenCalled()
  })

  it('confirms with the action button', async () => {
    const onConfirm = vi.fn()
    render(<Harness onConfirm={onConfirm} />)

    await userEvent.click(screen.getByRole('button', { name: 'Pasife Al' }))
    const dialog = screen.getByRole('dialog')
    await userEvent.click(within(dialog).getByRole('button', { name: 'Pasife Al' }))

    expect(onConfirm).toHaveBeenCalledOnce()
  })
})
